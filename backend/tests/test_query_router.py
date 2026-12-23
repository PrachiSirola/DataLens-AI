"""Tests for query_router.py — query classification and status semantics."""

import pytest

from app.services.query_router import (
    determine_query_type,
    build_status_enrichment,
    format_passages_for_llm,
    build_knowledge_prompt,
    _find_categorical_columns,
    MAX_CATEGORICAL_CARDINALITY,
)


# ── determine_query_type tests ───────────────────────────────────────

class TestDetermineQueryType:
    def test_sql_only_datasets(self):
        """Only tabular datasets → always SQL."""
        assert determine_query_type("what is a denial of service", True, False) == "sql"

    def test_knowledge_only_datasets(self):
        """Only knowledge datasets → always knowledge."""
        assert determine_query_type("how many rows", False, True) == "knowledge"

    def test_no_datasets(self):
        """No datasets → SQL (will produce helpful error)."""
        assert determine_query_type("hello", False, False) == "sql"

    def test_data_signals_route_to_sql(self):
        """Clear data questions → SQL when both available."""
        assert determine_query_type("how many employees are present today", True, True) == "sql"
        assert determine_query_type("show all rows", True, True) == "sql"
        assert determine_query_type("total salary by department", True, True) == "sql"

    def test_knowledge_signals_route_to_knowledge(self):
        """Clear knowledge questions → knowledge when both available."""
        assert determine_query_type("what is a denial of service attack", True, True) == "knowledge"
        assert determine_query_type("explain cross-site scripting vulnerability", True, True) == "knowledge"
        assert determine_query_type("describe the mitigation steps for SQL injection", True, True) == "knowledge"

    def test_mixed_signals_route_to_hybrid(self):
        """Mixed signals → hybrid."""
        # Contains both "how many" (data) and "vulnerability" (knowledge)
        assert determine_query_type("how many vulnerability types exist", True, True) == "hybrid"

    def test_interrogative_defaults_to_knowledge(self):
        """Interrogative without specific signals → knowledge."""
        assert determine_query_type("what are the key ideas in this document", True, True) == "knowledge"

    def test_ambiguous_defaults_to_sql(self):
        """Ambiguous non-interrogative → SQL."""
        assert determine_query_type("show data", True, True) == "sql"


# ── build_status_enrichment tests ────────────────────────────────────

class TestBuildStatusEnrichment:
    def test_no_categorical_columns(self):
        """High-cardinality columns are not listed."""
        many = [f"v{i}" for i in range(MAX_CATEGORICAL_CARDINALITY + 1)]
        assert build_status_enrichment({"name": many}) == ""
        assert build_status_enrichment({}) == ""

    def test_lists_actual_values(self):
        """The model is shown the real values, whatever the domain."""
        result = build_status_enrichment({
            "attendance_status": ["present", "late", "absent"],
            "category": ["Furniture", "Electronics"],
        })
        assert '"attendance_status"' in result and '"category"' in result
        assert "present, late, absent" in result
        assert "Furniture, Electronics" in result

    def test_case_insensitive_instruction_included(self):
        assert "LOWER()" in build_status_enrichment({"status": ["Present", "Absent"]})


# ── _find_categorical_columns tests ──────────────────────────────────

class TestFindCategoricalColumns:
    def test_keeps_low_cardinality_only(self):
        limit = MAX_CATEGORICAL_CARDINALITY
        result = _find_categorical_columns({
            "at_limit": [str(i) for i in range(limit)],
            "over_limit": [str(i) for i in range(limit + 1)],
            "empty": [],
        })
        assert set(result) == {"at_limit"}


# ── format_passages_for_llm tests ────────────────────────────────────

class TestFormatPassages:
    def test_empty_chunks(self):
        assert "No relevant passages" in format_passages_for_llm([])

    def test_formats_with_page_numbers(self):
        chunks = [
            {"page_num": 5, "content": "Denial of service is an attack."},
            {"page_num": 12, "content": "Mitigation includes rate limiting."},
        ]
        result = format_passages_for_llm(chunks)
        assert "Page 5" in result
        assert "Page 12" in result
        assert "Denial of service" in result
        assert "Mitigation" in result


# ── build_knowledge_prompt tests ─────────────────────────────────────

class TestBuildKnowledgePrompt:
    def test_structure(self):
        chunks = [{"page_num": 1, "content": "Some content here."}]
        messages = build_knowledge_prompt("What is X?", chunks)
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert "What is X?" in messages[1]["content"]
        assert "PASSAGES" in messages[0]["content"]
        assert "Some content here" in messages[0]["content"]

    def test_grounding_instructions(self):
        """System prompt includes grounding instructions."""
        messages = build_knowledge_prompt("test", [{"page_num": 1, "content": "data"}])
        system = messages[0]["content"]
        assert "ONLY based on" in system
        assert "[Passage 2]" in system
        assert "Do NOT make up" in system
