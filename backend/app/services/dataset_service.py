"""
Dataset management service — orchestrates upload, processing, and storage.

Phase 4: Added dual-indexing for PDFs/DOCX:
  - Tabular path (DuckDB tables) for structured data
  - Knowledge path (text chunks + embeddings) for prose documents
  - Auto-detection of content type
"""

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId

from app.config import settings
from app.database import get_db
from app.services.file_processor import process_file, FileProcessingError
from app.services.duckdb_engine import register_dataframe, drop_table
from app.services.document_processor import is_tabular_content
from app.services.pdf_processor import read_pdf
from app.services.text_search_engine import (
    store_chunks,
    delete_chunks,
    embed_missing,
)

logger = logging.getLogger(__name__)


ALLOWED_TYPES = {"csv", "xlsx", "xls", "pdf"}
MAX_PENDING_PDFS = 3  # per user
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


def _get_file_type(filename: str) -> str:
    """Extract and validate file type from filename."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "doc":
        ext = "docx"  # Treat .doc as .docx (best effort)
    if ext not in ALLOWED_TYPES:
        raise ValueError(
            f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(ALLOWED_TYPES))}"
        )
    return ext


async def upload_dataset(
    user_id: str,
    filename: str,
    file_bytes: bytes,
) -> dict:
    """
    Process an uploaded file and register it in DuckDB and/or knowledge store.

    Flow:
      CSV/Excel → always tabular (DuckDB table)
      PDF       → returned as "processing", then read in the background:
        - text, headings, tables and scans → knowledge chunks
        - mostly tabular → DuckDB table as well (mixed)
    """
    db = get_db()

    # Validate
    file_type = _get_file_type(filename)
    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError(f"File too large. Maximum size: {MAX_FILE_SIZE // (1024*1024)} MB.")
    if len(file_bytes) == 0:
        raise ValueError("File is empty.")
    if file_type == "pdf":
        if b"%PDF-" not in file_bytes[:1024]:
            raise ValueError("This file is not a valid PDF.")
        pending = await db.datasets.count_documents(
            {"user_id": ObjectId(user_id), "file_type": "pdf", "status": "processing"}
        )
        if pending >= MAX_PENDING_PDFS:
            raise ValueError(f"{pending} PDFs are still being processed. Please wait for one to finish.")

    # Create dataset record (status: processing)
    now = datetime.now(timezone.utc)
    dataset_doc = {
        "user_id": ObjectId(user_id),
        "original_filename": filename,
        "file_type": file_type,
        "file_size": len(file_bytes),
        "row_count": None,
        "column_count": None,
        "columns": [],
        "table_name": "",
        "content_type": "tabular",
        "chunk_count": None,
        "status": "processing",
        "error_message": None,
        "uploaded_at": now,
    }
    result = await db.datasets.insert_one(dataset_doc)
    dataset_id = str(result.inserted_id)

    try:
        # Save raw file early (needed for re-processing)
        user_upload_dir = settings.uploads_dir / user_id
        user_upload_dir.mkdir(parents=True, exist_ok=True)
        raw_path = user_upload_dir / f"{dataset_id}.{file_type}"
        raw_path.write_bytes(file_bytes)

        # ── Route by file type ───────────────────────────────────
        if file_type == "pdf":
            dataset_doc["_id"] = result.inserted_id
            run_in_background(_process_pdf(user_id, dataset_id, filename, raw_path))
            return _serialize(dataset_doc)
        await _process_tabular(user_id, dataset_id, filename, file_bytes, file_type, dataset_doc)

        # Update dataset record → ready
        await db.datasets.update_one(
            {"_id": result.inserted_id},
            {"$set": {
                "table_name": dataset_doc.get("table_name", ""),
                "row_count": dataset_doc.get("row_count"),
                "column_count": dataset_doc.get("column_count"),
                "columns": dataset_doc.get("columns", []),
                "sheet_names": dataset_doc.get("sheet_names"),
                "content_type": dataset_doc.get("content_type", "tabular"),
                "chunk_count": dataset_doc.get("chunk_count"),
                "status": "ready",
            }},
        )
        dataset_doc["_id"] = result.inserted_id
        dataset_doc["status"] = "ready"

        logger.info(
            f"Dataset uploaded: {filename} → type={dataset_doc['content_type']} "
            f"(table={dataset_doc.get('table_name', 'none')}, "
            f"chunks={dataset_doc.get('chunk_count', 0)})"
        )

    except (FileProcessingError, Exception) as e:
        error_msg = str(e)
        await db.datasets.update_one(
            {"_id": result.inserted_id},
            {"$set": {"status": "error", "error_message": error_msg}},
        )
        dataset_doc.update({
            "_id": result.inserted_id,
            "status": "error",
            "error_message": error_msg,
        })
        logger.error(f"Dataset processing failed: {filename} — {error_msg}")

    return _serialize(dataset_doc)


async def _process_tabular(
    user_id: str,
    dataset_id: str,
    filename: str,
    file_bytes: bytes,
    file_type: str,
    doc: dict,
):
    """Process a CSV/Excel file as pure tabular data."""
    df = process_file(file_bytes, filename, file_type)
    table_name, row_count, col_count, columns = register_dataframe(
        user_id=user_id,
        dataset_id=dataset_id,
        filename=filename,
        df=df,
    )
    doc.update({
        "table_name": table_name,
        "row_count": row_count,
        "column_count": col_count,
        "columns": columns,
        "sheet_names": df.attrs.get("sheet_names"),
        "content_type": "tabular",
    })


# One PDF at a time: OCR and table detection are the backend's heaviest work.
# Waiting jobs hold only a file path, because the upload is already on disk.
_pdf_slot = asyncio.Semaphore(1)
_background: set[asyncio.Task] = set()


def run_in_background(coro):
    """Start a task and keep a reference, or asyncio may drop it before it finishes."""
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


async def _process_pdf(user_id: str, dataset_id: str, filename: str, path: Path):
    """Read a PDF into searchable chunks, and into a SQL table when it is mostly tabular."""
    datasets = get_db().datasets
    key = {"_id": ObjectId(dataset_id), "user_id": ObjectId(user_id)}
    table_name = ""
    async with _pdf_slot:
        if not await datasets.find_one(key, {"_id": 1}):
            return  # deleted while waiting
        try:
            content = await asyncio.to_thread(read_pdf, path)
            fields = {
                "content_type": "knowledge",
                "chunk_count": len(content.chunks),
                "page_count": content.page_count,
                "notice": content.notice,
                "status": "ready",
            }
            if content.is_table:
                try:
                    df = await asyncio.to_thread(process_file, path.read_bytes(), filename, "pdf")
                    if is_tabular_content(df, "pdf"):
                        table_name, rows, cols, columns = register_dataframe(
                            user_id=user_id, dataset_id=dataset_id, filename=filename, df=df,
                        )
                        fields.update({
                            "content_type": "mixed", "table_name": table_name,
                            "row_count": rows, "column_count": cols, "columns": columns,
                        })
                except Exception as e:
                    logger.info(f"No SQL table from {filename}: {e}")

            store_chunks(user_id, dataset_id, content.chunks)
            await embed_missing(user_id)
        except Exception as e:
            logger.error(f"PDF processing failed: {filename}: {e}")
            message = str(e) if isinstance(e, FileProcessingError) else "This PDF could not be processed."
            fields = {"status": "error", "error_message": message}

        result = await datasets.update_one(key, {"$set": fields})
        if not result.matched_count:  # deleted while processing
            delete_chunks(user_id, dataset_id)
            if table_name:
                drop_table(user_id, table_name)
            path.unlink(missing_ok=True)


async def fail_interrupted_uploads():
    """PDF jobs live in memory, so a restart ends them. Say so instead of showing them as processing forever."""
    await get_db().datasets.update_many(
        {"status": "processing", "file_type": "pdf"},
        {"$set": {"status": "error", "error_message": "Processing was interrupted. Please upload this file again."}},
    )


async def list_user_datasets(user_id: str) -> list[dict]:
    """List all datasets for a user."""
    db = get_db()
    cursor = db.datasets.find(
        {"user_id": ObjectId(user_id)}
    ).sort("uploaded_at", -1)
    docs = await cursor.to_list(length=200)
    return [_serialize(d) for d in docs]


async def get_dataset(user_id: str, dataset_id: str) -> dict | None:
    """Get a single dataset by ID, only if it belongs to the user."""
    db = get_db()
    doc = await db.datasets.find_one({
        "_id": ObjectId(dataset_id),
        "user_id": ObjectId(user_id),
    })
    return _serialize(doc) if doc else None


async def delete_dataset(user_id: str, dataset_id: str) -> bool:
    """Delete a dataset, its DuckDB table, knowledge chunks, and raw file."""
    db = get_db()
    doc = await db.datasets.find_one({
        "_id": ObjectId(dataset_id),
        "user_id": ObjectId(user_id),
    })
    if not doc:
        return False

    # Remove DuckDB table
    if doc.get("table_name"):
        drop_table(user_id, doc["table_name"])

    # Remove knowledge chunks
    delete_chunks(user_id, dataset_id)

    # Remove raw file
    raw_path = settings.uploads_dir / user_id / f"{dataset_id}.{doc['file_type']}"
    if raw_path.exists():
        raw_path.unlink()

    # Remove MongoDB record
    await db.datasets.delete_one({"_id": doc["_id"]})

    logger.info(f"Dataset deleted: {doc['original_filename']} (user {user_id})")
    return True


def _serialize(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "original_filename": doc["original_filename"],
        "file_type": doc["file_type"],
        "file_size": doc["file_size"],
        "row_count": doc.get("row_count"),
        "column_count": doc.get("column_count"),
        "columns": doc.get("columns", []),
        "table_name": doc.get("table_name", ""),
        "sheet_names": doc.get("sheet_names"),
        "content_type": doc.get("content_type", "tabular"),
        "chunk_count": doc.get("chunk_count"),
        "page_count": doc.get("page_count"),
        "notice": doc.get("notice"),
        "status": doc.get("status", "processing"),
        "error_message": doc.get("error_message"),
        "uploaded_at": doc["uploaded_at"],
    }
