"""Query routes — natural language questions against uploaded datasets.

Phase 4: Added query routing for SQL analytics vs. knowledge retrieval (RAG).
"""

import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.middleware.auth import get_current_user
from app.models.dataset import QueryRequest, QueryResponse
from app.services.dataset_service import list_user_datasets, run_in_background
from app.services.document_qa import (
    DOCUMENT_WORD,
    answer_from_passages,
    find_passages,
    is_about_documents,
    is_follow_up,
    is_summary_request,
    named_documents,
    summarize_document,
)
from app.services.duckdb_engine import execute_query, get_all_column_names
from app.services.ai_query_engine import ask_question
from app.services.example_bank import add_example, delete_example, list_examples
from pydantic import BaseModel, Field
from app.services.query_router import determine_query_type
from app.services.text_search_engine import embed_missing, has_knowledge_chunks

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/query", tags=["query"])


@router.post("", response_model=QueryResponse)
async def query_datasets(
    body: QueryRequest,
    user: dict = Depends(get_current_user),
):
    """Ask a natural language question — routed to SQL or knowledge retrieval."""
    user_id = user["id"]
    question = body.question

    # Resolve which tables / datasets to query. Everything below works on this
    # list, which only ever holds the caller's own datasets.
    datasets = await list_user_datasets(user_id)
    if body.dataset_ids:
        datasets = [d for d in datasets if d["id"] in body.dataset_ids]
    ready = [d for d in datasets if d["status"] == "ready"]
    documents = [d for d in ready if d["content_type"] in ("knowledge", "mixed")]
    if documents and not has_knowledge_chunks(user_id, [d["id"] for d in documents]):
        documents = []

    named = named_documents(question, documents)
    if named:
        ready = documents = named
    table_names = [d["table_name"] for d in ready if d["table_name"]]

    if not table_names and not documents:
        raise HTTPException(
            status_code=400,
            detail="Your PDF is still being read. Please try again in a moment."
            if any(d["status"] == "processing" for d in datasets)
            else "No datasets available. Upload a CSV, Excel, or PDF file first.",
        )

    if not documents:
        return await _handle_sql(user_id, question, table_names)

    return await _handle_with_documents(
        user_id, question, table_names, documents, [h.model_dump() for h in body.history]
    )


async def _handle_with_documents(
    user_id: str, question: str, table_names: list[str], documents: list[dict], history: list[dict],
) -> QueryResponse:
    """Choose between a summary, document passages and SQL when the user has documents."""
    names_document = bool(DOCUMENT_WORD.search(question))
    other_tables = set(table_names) - {d["table_name"] for d in documents}

    if is_summary_request(question, documents) and (names_document or not other_tables):
        if len(documents) > 1:
            return QueryResponse(
                question=question,
                answer="Which document should I summarize?",
                query_type="knowledge",
                dataset_options=[{"id": d["id"], "label": d["original_filename"]} for d in documents],
            )
        return _knowledge_response(question, await summarize_document(user_id, documents[0]))

    # Get column names for schema-aware routing (lightweight call)
    column_names = get_all_column_names(user_id, table_names) if table_names else []
    query_type = determine_query_type(
        question, bool(table_names), True,
        column_names=column_names, table_names=table_names,
    )
    after_document_answer = bool(history) and history[-1]["query_type"] == "knowledge"
    if names_document:
        has_own_table = any(d["table_name"] for d in documents)
        query_type = "hybrid" if has_own_table and query_type != "knowledge" else "knowledge"
    elif after_document_answer and is_follow_up(question, history):
        query_type = "knowledge"

    chunks = None
    if query_type != "knowledge":
        chunks = await find_passages(user_id, question, documents, history)
        if is_about_documents(question, chunks, column_names, table_names):
            query_type = "knowledge"
    logger.info(f"Query routed as '{query_type}'")

    if query_type != "knowledge":
        # Try SQL first; if it finds nothing, use the documents
        sql_result = await ask_question(
            user_id=user_id, question=question, table_names=table_names, conversation_history=None,
        )
        if sql_result.get("data") or sql_result.get("ambiguous_tables") or not chunks:
            return await _sql_response(user_id, sql_result)

    if chunks is None:
        chunks = await find_passages(user_id, question, documents, history)
    if any("similarity" in c for c in chunks):
        # The model is reachable, so finish documents uploaded while it was offline
        run_in_background(embed_missing(user_id))
    return _knowledge_response(question, await answer_from_passages(question, chunks, documents, history))


def _knowledge_response(question: str, result: dict) -> QueryResponse:
    return QueryResponse(
        question=question,
        answer=result["answer"],
        query_type="knowledge",
        sources=result["sources"],
    )


async def _handle_sql(user_id: str, question: str, table_names: list[str]) -> QueryResponse:
    """SQL analytics path — existing NL→SQL pipeline."""
    result = await ask_question(
        user_id=user_id,
        question=question,
        table_names=table_names,
        conversation_history=None,
    )
    return await _sql_response(user_id, result)


async def _sql_response(user_id: str, result: dict) -> QueryResponse:
    """Build the response, offering dataset choices when the question was ambiguous."""
    tables = result.pop("ambiguous_tables", None)
    if tables:
        labels = {
            d["table_name"]: {
                "id": d["id"],
                "label": " · ".join([d["original_filename"], *(d["sheet_names"] or [])]),
            }
            for d in await list_user_datasets(user_id) if d["status"] == "ready"
        }
        result["dataset_options"] = [labels[t] for t in tables if t in labels]
    return QueryResponse(**result)


@router.get("/tables")
async def list_tables(user: dict = Depends(get_current_user)):
    """List DuckDB tables available to the user."""
    from app.services.duckdb_engine import list_tables as _list_tables

    tables = _list_tables(user["id"])
    return {"tables": tables}


@router.get("/export")
async def export_query_csv(
    sql: str = Query(..., min_length=1, description="SQL query to export"),
    user: dict = Depends(get_current_user),
):
    """Execute a SQL query and return the results as a downloadable CSV."""
    user_id = user["id"]
    try:
        rows, total = execute_query(user_id, sql)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not rows:
        raise HTTPException(status_code=404, detail="Query returned no results.")

    # Build CSV in memory
    buf = io.StringIO()
    cols = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=export.csv"},
    )



class FeedbackRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    sql: str = Field(min_length=1, max_length=5000)


@router.post("/feedback")
async def query_feedback(body: FeedbackRequest, user: dict = Depends(get_current_user)):
    """Thumbs-up: store a verified question/SQL pair to improve future answers."""
    stored = await add_example(user["id"], body.question, body.sql)
    return {"stored": stored}


@router.get("/examples")
async def get_examples(user: dict = Depends(get_current_user)):
    """List this user's verified question/SQL pairs."""
    return {"examples": list_examples(user["id"])}


@router.delete("/examples/{ex_id}")
async def remove_example(ex_id: str, user: dict = Depends(get_current_user)):
    """Forget one verified pair so it no longer guides SQL generation."""
    if not delete_example(user["id"], ex_id):
        raise HTTPException(status_code=404, detail="Example not found.")
    return {"deleted": True}
