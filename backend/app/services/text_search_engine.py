"""
Text Search Engine — Phase 4 of DataLensAI.

Hybrid retrieval for knowledge documents (prose PDFs, DOCX, etc.).
Combines DuckDB FTS (BM25 keyword search) with Ollama embeddings
(semantic similarity), merged via Reciprocal Rank Fusion.

Storage:
    Each user gets a separate DuckDB file (``{user_id}_knowledge.duckdb``)
    that holds text chunks + precomputed embeddings.
"""

import logging
import re
from pathlib import Path

import duckdb

from app.config import settings
from app.services.ollama_client import ollama_post

logger = logging.getLogger(__name__)

# Reciprocal Rank Fusion constant
RRF_K = 60


# ── Storage helpers ──────────────────────────────────────────────────

def _knowledge_db_path(user_id: str) -> Path:
    return settings.duckdb_dir / f"{user_id}_knowledge.duckdb"


def _connect(user_id: str) -> duckdb.DuckDBPyConnection:
    """Open the user's knowledge DB. DuckDB requires the same settings on every
    connection to one file, so all access goes through here."""
    return duckdb.connect(
        str(_knowledge_db_path(user_id)),
        config={"memory_limit": "128MB", "threads": 1},
    )


def _ensure_tables(con: duckdb.DuckDBPyConnection):
    """Create the chunks table if it doesn't exist."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id          INTEGER PRIMARY KEY,
            dataset_id  VARCHAR NOT NULL,
            content     VARCHAR NOT NULL,
            page_num    INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            embedding   FLOAT[]
        )
    """)


def store_chunks(
    user_id: str,
    dataset_id: str,
    chunks: list,  # list[TextChunk]
    embeddings: list[list[float]] | None = None,
):
    """
    Persist text chunks (with optional embeddings) into the knowledge DB.
    """
    con = _connect(user_id)
    try:
        _ensure_tables(con)

        # Get next id
        max_id = con.execute(
            "SELECT COALESCE(MAX(id), 0) FROM chunks"
        ).fetchone()[0]

        for i, chunk in enumerate(chunks):
            embedding = embeddings[i] if embeddings and i < len(embeddings) else None

            max_id += 1
            con.execute(
                "INSERT INTO chunks (id, dataset_id, content, page_num, chunk_index, embedding) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [max_id, dataset_id, chunk.content, chunk.page_num, chunk.chunk_index, embedding],
            )

        # (Re-)build FTS index after insert
        _rebuild_fts(con)
        logger.info(f"Stored {len(chunks)} chunks for dataset {dataset_id}")
    finally:
        con.close()


def delete_chunks(user_id: str, dataset_id: str):
    """Remove all chunks for a specific dataset."""
    db_path = _knowledge_db_path(user_id)
    if not db_path.exists():
        return
    con = _connect(user_id)
    try:
        _ensure_tables(con)
        con.execute("DELETE FROM chunks WHERE dataset_id = ?", [dataset_id])
        _rebuild_fts(con)
    finally:
        con.close()


def has_knowledge_chunks(user_id: str, dataset_ids: list[str] | None = None) -> bool:
    """Check whether the user has any text chunks indexed."""
    db_path = _knowledge_db_path(user_id)
    if not db_path.exists():
        return False
    con = _connect(user_id)
    try:
        if dataset_ids is not None:
            if not dataset_ids:
                return False
            placeholders = ", ".join("?" for _ in dataset_ids)
            row = con.execute(
                f"SELECT COUNT(*) FROM chunks WHERE dataset_id IN ({placeholders})",
                dataset_ids,
            ).fetchone()
        else:
            row = con.execute("SELECT COUNT(*) FROM chunks").fetchone()
        return (row[0] or 0) > 0
    except duckdb.Error:
        return False
    finally:
        con.close()


def get_chunk_count(user_id: str, dataset_id: str) -> int:
    """Return the number of chunks for a specific dataset."""
    db_path = _knowledge_db_path(user_id)
    if not db_path.exists():
        return 0
    con = _connect(user_id)
    try:
        row = con.execute(
            "SELECT COUNT(*) FROM chunks WHERE dataset_id = ?", [dataset_id]
        ).fetchone()
        return row[0] or 0
    except duckdb.Error:
        return 0
    finally:
        con.close()


# ── FTS helpers ──────────────────────────────────────────────────────

def _rebuild_fts(con: duckdb.DuckDBPyConnection):
    """Drop and rebuild the FTS index on the chunks table."""
    try:
        con.execute("INSTALL fts; LOAD fts;")
    except duckdb.Error:
        try:
            con.execute("LOAD fts;")
        except duckdb.Error:
            logger.warning("FTS extension not available — keyword search will use LIKE fallback")
            return

    try:
        con.execute("PRAGMA drop_fts_index('chunks')")
    except duckdb.Error:
        pass  # no existing index

    try:
        con.execute(
            "PRAGMA create_fts_index('chunks', 'id', 'content', overwrite=1)"
        )
    except duckdb.Error as e:
        logger.warning(f"FTS index creation failed: {e}")


# ── Embedding via Ollama ─────────────────────────────────────────────

# nomic-embed-text is trained with these prefixes; search is less accurate without them
DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "
EMBED_BATCH_SIZE = 16


async def _get_embedding(text: str) -> list[float] | None:
    """Get embedding vector from Ollama for a single text.

    Timeout is 45 s to survive a cold model load; later calls are fast.
    """
    payload = {"model": settings.ollama_embed_model, "input": text}
    try:
        data = await ollama_post("/api/embed", payload, 45.0)
        embeddings = data.get("embeddings")
        return embeddings[0] if embeddings else None
    except Exception as e:
        logger.warning(f"Embedding call failed: {e}")
        return None


async def get_embeddings_batch(texts: list[str]) -> list[list[float] | None]:
    """
    Get embeddings for a batch of texts in a SINGLE Ollama call.
    The /api/embed endpoint accepts a list of strings as 'input'.
    Falls back gracefully if the model is unavailable.
    """
    if not texts:
        return []

    payload = {"model": settings.ollama_embed_model, "input": texts}
    try:
        data = await ollama_post("/api/embed", payload, 120.0)
        embeddings = data.get("embeddings", [])
        # Pad with None if fewer embeddings returned than texts
        return embeddings + [None] * (len(texts) - len(embeddings))
    except Exception as e:
        logger.warning(f"Batch embedding failed, skipping: {e}")
        return [None] * len(texts)


_embedding_users: set[str] = set()


async def embed_missing(user_id: str):
    """Embed the user's chunks that have no vector yet, one small batch at a time.

    Runs after an upload, and again after a search if the model was offline then.
    """
    if user_id in _embedding_users or not _knowledge_db_path(user_id).exists():
        return
    _embedding_users.add(user_id)
    try:
        while True:
            con = _connect(user_id)
            try:
                rows = con.execute(
                    "SELECT id, content FROM chunks WHERE embedding IS NULL ORDER BY id LIMIT ?",
                    [EMBED_BATCH_SIZE],
                ).fetchall()
            finally:
                con.close()
            if not rows:
                return
            vectors = await get_embeddings_batch([DOCUMENT_PREFIX + content for _, content in rows])
            if not all(vectors):
                return  # model offline or busy: keyword search still works
            if not _knowledge_db_path(user_id).exists():
                return  # account removed meanwhile
            con = _connect(user_id)
            try:
                con.executemany(
                    "UPDATE chunks SET embedding = ? WHERE id = ?",
                    [[vector, row[0]] for vector, row in zip(vectors, rows)],
                )
            finally:
                con.close()
    except duckdb.Error as e:
        logger.warning(f"Embedding documents stopped: {e}")
    finally:
        _embedding_users.discard(user_id)


# ── Search functions ─────────────────────────────────────────────────

_COLUMNS = "id, dataset_id, content, page_num, chunk_index"


def _rows_to_chunks(rows: list[tuple]) -> list[dict]:
    keys = ("id", "dataset_id", "content", "page_num", "chunk_index", "score")
    return [dict(zip(keys, row)) for row in rows]


def _dataset_filter(dataset_ids: list[str] | None) -> tuple[str, list[str]]:
    if dataset_ids is None:
        return "", []
    return f" AND dataset_id IN ({', '.join('?' for _ in dataset_ids)})", list(dataset_ids)


def _fts_search(
    con: duckdb.DuckDBPyConnection,
    query: str,
    dataset_ids: list[str] | None,
    top_k: int = 20,
) -> list[dict]:
    """Full-text search using DuckDB FTS (BM25 scoring)."""
    where, params = _dataset_filter(dataset_ids)
    try:
        return _rows_to_chunks(con.execute(
            f"SELECT * FROM (SELECT {_COLUMNS}, fts_main_chunks.match_bm25(id, ?) AS score FROM chunks) "
            f"WHERE score IS NOT NULL{where} ORDER BY score DESC LIMIT {top_k}",
            [query, *params],
        ).fetchall())
    except duckdb.Error:
        # Fallback: LIKE-based search
        return _like_search(con, query, dataset_ids, top_k)


def _like_search(
    con: duckdb.DuckDBPyConnection,
    query: str,
    dataset_ids: list[str] | None,
    top_k: int = 20,
) -> list[dict]:
    """Fallback keyword search: chunks containing the most query words first."""
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 3][:8]
    if not words:
        return []
    score = " + ".join("CAST(contains(LOWER(content), ?) AS INTEGER)" for _ in words)
    where, params = _dataset_filter(dataset_ids)
    try:
        return _rows_to_chunks(con.execute(
            f"SELECT * FROM (SELECT {_COLUMNS}, {score} AS score FROM chunks) "
            f"WHERE score > 0{where} ORDER BY score DESC, id LIMIT {top_k}",
            [*words, *params],
        ).fetchall())
    except duckdb.Error:
        return []


def _embedding_search(
    con: duckdb.DuckDBPyConnection,
    query_embedding: list[float],
    dataset_ids: list[str] | None,
    top_k: int = 20,
) -> list[dict]:
    """Semantic search using cosine similarity, computed inside DuckDB."""
    where, params = _dataset_filter(dataset_ids)
    try:
        return _rows_to_chunks(con.execute(
            f"SELECT {_COLUMNS}, list_cosine_similarity(embedding, ?::FLOAT[]) AS score FROM chunks "
            f"WHERE embedding IS NOT NULL{where} ORDER BY score DESC LIMIT {top_k}",
            [query_embedding, *params],
        ).fetchall())
    except duckdb.Error as e:
        logger.warning(f"Semantic search failed: {e}")
        return []


def get_chunks(user_id: str, dataset_ids: list[str], pages: tuple[int, int] | None = None) -> list[dict]:
    """A document's chunks in reading order, optionally for a page range only."""
    if not dataset_ids or not _knowledge_db_path(user_id).exists():
        return []
    where, params = _dataset_filter(dataset_ids)
    if pages:
        where += " AND page_num BETWEEN ? AND ?"
        params += pages
    con = _connect(user_id)
    try:
        return _rows_to_chunks(con.execute(
            f"SELECT {_COLUMNS}, 1.0 FROM chunks WHERE TRUE{where} ORDER BY id", params
        ).fetchall())
    except duckdb.Error:
        return []
    finally:
        con.close()


# ── Hybrid search with RRF ───────────────────────────────────────────

async def hybrid_search(
    user_id: str,
    query: str,
    dataset_ids: list[str] | None = None,
    top_k: int = 5,
) -> list[dict]:
    """
    Combine FTS (keyword / BM25) and embedding (semantic) results
    using Reciprocal Rank Fusion.

    Returns top-k chunks ordered by combined relevance. Chunks found by meaning
    carry their cosine similarity as ``similarity``.
    """
    if dataset_ids == [] or not _knowledge_db_path(user_id).exists():
        return []

    # Embed before opening the DB: this can wait in the model queue
    query_embedding = await _get_embedding(QUERY_PREFIX + query)

    con = _connect(user_id)
    try:
        try:
            con.execute("LOAD fts;")
        except duckdb.Error:
            pass
        keyword_results = _fts_search(con, query, dataset_ids)
        semantic_results = _embedding_search(con, query_embedding, dataset_ids) if query_embedding else []
    finally:
        con.close()

    chunks: dict[int, dict] = {}
    for results in (keyword_results, semantic_results):
        for rank, item in enumerate(results):
            entry = chunks.setdefault(item["id"], {**item, "rrf_score": 0.0})
            entry["rrf_score"] += 1.0 / (RRF_K + rank + 1)
            if results is semantic_results:
                entry["similarity"] = item["score"]
    return sorted(chunks.values(), key=lambda c: c["rrf_score"], reverse=True)[:top_k]
