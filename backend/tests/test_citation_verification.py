"""
Tests for backend.app.agents.citation_verification — Deterministic Citation Verifier.

Exhaustive tests of the set-difference logic, text verification,
and edge cases.
"""

from backend.app.agents.citation_verification import (
    verify_citations,
    VerificationResult,
)


class TestVerifyCitationsIdCheck:
    """Test the core set-difference ID verification."""

    def test_all_valid(self, sample_context_chunks):
        """All cited IDs match context → verified=True."""
        citations = [
            {"chunk_id": "companies_act_2013_s185_chunk_0"},
            {"chunk_id": "companies_act_2013_s186_chunk_0"},
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True
        assert result.invalid_ids == []
        assert result.total_citations == 2
        assert result.valid_citations == 2

    def test_one_invalid(self, sample_context_chunks):
        """One fabricated ID → verified=False, that ID flagged."""
        citations = [
            {"chunk_id": "companies_act_2013_s185_chunk_0"},
            {"chunk_id": "FAKE_ID_12345"},
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is False
        assert "FAKE_ID_12345" in result.invalid_ids
        assert result.total_citations == 2
        assert result.valid_citations == 1

    def test_all_invalid(self, sample_context_chunks):
        """All fabricated IDs → verified=False."""
        citations = [
            {"chunk_id": "FAKE_1"},
            {"chunk_id": "FAKE_2"},
            {"chunk_id": "FAKE_3"},
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is False
        assert len(result.invalid_ids) == 3
        assert result.valid_citations == 0

    def test_empty_citations(self, sample_context_chunks):
        """No citations to verify → verified=True (vacuously)."""
        result = verify_citations([], sample_context_chunks)
        assert result.verified is True
        assert result.total_citations == 0

    def test_empty_context(self):
        """Any citation against empty context → invalid."""
        citations = [{"chunk_id": "c1"}]
        result = verify_citations(citations, [])
        assert result.verified is False
        assert "c1" in result.invalid_ids

    def test_both_empty(self):
        """No citations, no context → verified=True."""
        result = verify_citations([], [])
        assert result.verified is True

    def test_duplicate_citations(self, sample_context_chunks):
        """Same chunk_id cited twice → counted once in set."""
        citations = [
            {"chunk_id": "companies_act_2013_s185_chunk_0"},
            {"chunk_id": "companies_act_2013_s185_chunk_0"},
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True
        assert result.total_citations == 1  # Deduplicated by set

    def test_citation_without_chunk_id(self, sample_context_chunks):
        """Citation missing chunk_id is skipped."""
        citations = [
            {"quote": "Some text without chunk_id"},
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True  # No IDs to validate

    def test_set_difference_logic(self):
        """Explicitly test the core: invalid = cited_ids - context_ids."""
        context = [
            {"chunk_id": "A", "text": "text A"},
            {"chunk_id": "B", "text": "text B"},
            {"chunk_id": "C", "text": "text C"},
        ]
        citations = [
            {"chunk_id": "A"},
            {"chunk_id": "B"},
            {"chunk_id": "D"},  # Not in context
            {"chunk_id": "E"},  # Not in context
        ]
        result = verify_citations(citations, context)
        assert result.verified is False
        assert set(result.invalid_ids) == {"D", "E"}


class TestVerifyCitationsTextCheck:
    """Test text (quote) verification (CHG-009)."""

    def test_valid_quote(self, sample_context_chunks):
        """Quote that appears in chunk text → no invalid_quotes."""
        citations = [
            {
                "chunk_id": "companies_act_2013_s185_chunk_0",
                "quote": "No company shall directly or indirectly advance any loan",
            }
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True
        assert result.invalid_quotes == []

    def test_invalid_quote(self, sample_context_chunks):
        """Fabricated quote → detected."""
        citations = [
            {
                "chunk_id": "companies_act_2013_s185_chunk_0",
                "quote": "This is completely fabricated legal text that was never written in any legislation whatsoever in history",
            }
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is False
        assert len(result.invalid_quotes) > 0

    def test_case_insensitive_quote_match(self, sample_context_chunks):
        """Quotes should match case-insensitively."""
        citations = [
            {
                "chunk_id": "companies_act_2013_s185_chunk_0",
                "quote": "NO COMPANY SHALL DIRECTLY OR INDIRECTLY ADVANCE ANY LOAN",
            }
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True

    def test_empty_quote_skipped(self, sample_context_chunks):
        """Empty quotes are not verified."""
        citations = [
            {
                "chunk_id": "companies_act_2013_s185_chunk_0",
                "quote": "",
            }
        ]
        result = verify_citations(citations, sample_context_chunks)
        assert result.verified is True


class TestVerificationResult:
    """Test the VerificationResult dataclass."""

    def test_default_values(self):
        r = VerificationResult(verified=True)
        assert r.verified is True
        assert r.invalid_ids == []
        assert r.invalid_quotes == []
        assert r.total_citations == 0
        assert r.valid_citations == 0

    def test_full_result(self):
        r = VerificationResult(
            verified=False,
            invalid_ids=["c1", "c2"],
            invalid_quotes=["q1"],
            total_citations=5,
            valid_citations=3,
        )
        assert r.verified is False
        assert len(r.invalid_ids) == 2
        assert r.valid_citations == 3
