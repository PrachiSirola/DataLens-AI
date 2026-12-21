"""Verified (question -> SQL) example bank.

Users confirm good answers with a thumbs-up; those pairs are stored per user
and the most similar ones are injected into the SQL prompt as few-shot
examples. Similarity uses Ollama embeddings, with a word-overlap fallback
when the embedding model is unavailable.

shortcut: JSONL file + linear scan, fine up to a few thousand examples;
move to DuckDB/Mongo when it grows past that.
"""

import hashlib
import json
import logging
import math
import re
import threading
from pathlib import Path

from app.services.text_search_engine import _get_embedding

logger = logging.getLogger(__name__)

BANK_PATH = Path(__file__).resolve().parents[2] / "data" / "example_bank.jsonl"
_lock = threading.Lock()
_WORD = re.compile(r"[a-z0-9]+")
_TABLE_REF = re.compile(r'(?:FROM|JOIN)\s+"([^"]+)"', re.IGNORECASE)


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _load(user_id: str) -> list[dict]:
    if not BANK_PATH.exists():
        return []
    out = []
    with _lock, BANK_PATH.open() as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("user_id") == user_id:
                out.append(rec)
    return out


async def add_example(user_id: str, question: str, sql: str) -> bool:
    """Store a user-verified pair. Returns False if invalid or a duplicate."""
    question, sql = question.strip(), sql.strip()
    if not question or not sql.upper().startswith("SELECT"):
        return False
    if any(r["question"].lower() == question.lower() and r["sql"] == sql for r in _load(user_id)):
        return False
    rec = {
        "user_id": user_id,
        "question": question,
        "sql": sql,
        "embedding": await _get_embedding(question),
    }
    BANK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, BANK_PATH.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return True


def example_id(rec: dict) -> str:
    """Stable id from content, so records stored before ids existed still work."""
    return hashlib.sha1(f"{rec['question']}\n{rec['sql']}".encode()).hexdigest()[:16]


def list_examples(user_id: str) -> list[dict]:
    return [
        {"id": example_id(r), "question": r["question"], "sql": r["sql"]}
        for r in _load(user_id)
    ]


def delete_example(user_id: str, ex_id: str) -> bool:
    """Remove one of this user's examples. Returns False if not found."""
    if not BANK_PATH.exists():
        return False
    with _lock:
        lines = BANK_PATH.read_text().splitlines(keepends=True)
        kept, removed = [], False
        for line in lines:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                kept.append(line)
                continue
            if not removed and rec.get("user_id") == user_id and example_id(rec) == ex_id:
                removed = True
                continue
            kept.append(line)
        if removed:
            tmp = BANK_PATH.with_suffix(".tmp")
            tmp.write_text("".join(kept))
            tmp.replace(BANK_PATH)  # atomic swap, no half-written bank on crash
    return removed


async def similar_examples(user_id: str, question: str, tables: list[str], k: int = 3) -> list[dict]:
    """Top-k verified examples for this user whose tables all exist right now."""
    pool = [
        r for r in _load(user_id)
        if all(t in tables for t in _TABLE_REF.findall(r["sql"]))
    ]
    if not pool:
        return []
    q_emb = await _get_embedding(question)
    q_words = _words(question)
    scored = []
    for r in pool:
        if q_emb and r.get("embedding"):
            score, floor = _cosine(q_emb, r["embedding"]), 0.6
        else:
            w = _words(r["question"])
            score, floor = len(q_words & w) / max(len(q_words | w), 1), 0.3
        if score >= floor:
            scored.append((score, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [r for _, r in scored[:k]]


def format_examples(examples: list[dict]) -> str:
    if not examples:
        return ""
    lines = ["\nVERIFIED EXAMPLES FROM THIS USER'S DATA (correct SQL for similar questions; follow their style and column choices):"]
    for r in examples:
        lines.append(f"Q: {r['question']}\nA: {r['sql']}")
    return "\n".join(lines) + "\n"
