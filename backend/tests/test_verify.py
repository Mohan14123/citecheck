"""
Tests for backend.app.graph.nodes.verify — Citation Verification Node.

Tests the verify_node LangGraph function and the should_retry conditional
edge function that drives the citation retry loop.
"""

from backend.app.graph.nodes.verify import verify_node, should_retry


class TestVerifyNode:
    """Test the citation verification LangGraph node."""

    def test_all_valid_citations(self, sample_context_chunks, sample_valid_citations):
        """All cited IDs exist in context → verified=True."""
        state = {
            "citations": sample_valid_citations,
            "context_chunks": sample_context_chunks,
        }
        result = verify_node(state)
        assert result["verified"] is True
        assert result["invalid_citations"] == []

    def test_invalid_citations_detected(
        self, sample_context_chunks, sample_invalid_citations
    ):
        """Fabricated IDs are detected → verified=False."""
        state = {
            "citations": sample_invalid_citations,
            "context_chunks": sample_context_chunks,
        }
        result = verify_node(state)
        assert result["verified"] is False
        assert "FABRICATED_CHUNK_ID_999" in result["invalid_citations"]
        assert "HALLUCINATED_SECTION_42" in result["invalid_citations"]

    def test_empty_citations(self, sample_context_chunks):
        """No citations → verified=True (nothing to invalidate)."""
        state = {
            "citations": [],
            "context_chunks": sample_context_chunks,
        }
        result = verify_node(state)
        assert result["verified"] is True

    def test_empty_context(self):
        """Citations against empty context → all invalid."""
        state = {
            "citations": [{"chunk_id": "c1", "quote": "test"}],
            "context_chunks": [],
        }
        result = verify_node(state)
        assert result["verified"] is False
        assert "c1" in result["invalid_citations"]

    def test_text_verification_valid_quote(self, sample_context_chunks):
        """Quote that exists in chunk text → no invalid_quotes."""
        state = {
            "citations": [
                {
                    "chunk_id": "companies_act_2013_s185_chunk_0",
                    "quote": "No company shall directly or indirectly advance any loan",
                }
            ],
            "context_chunks": sample_context_chunks,
        }
        result = verify_node(state)
        assert result["verified"] is True
        assert result["invalid_quotes"] == []

    def test_text_verification_invalid_quote(self, sample_context_chunks):
        """Quote that doesn't exist in chunk text → detected."""
        state = {
            "citations": [
                {
                    "chunk_id": "companies_act_2013_s185_chunk_0",
                    "quote": "This is completely fabricated legal text that does not appear anywhere in the actual document",
                }
            ],
            "context_chunks": sample_context_chunks,
        }
        result = verify_node(state)
        assert result["verified"] is False
        assert len(result["invalid_quotes"]) > 0


class TestShouldRetry:
    """Test the conditional edge function for the retry loop."""

    def test_verified_returns_pass(self):
        """Verification passed → proceed to format."""
        result = should_retry({"verified": True, "retry_count": 1})
        assert result == "pass"

    def test_first_failure_returns_retry(self):
        """First failure (retry_count=1 after reasoning increments) → retry."""
        result = should_retry({"verified": False, "retry_count": 1})
        assert result == "retry"

    def test_second_failure_returns_pass(self):
        """Second failure (retry_count=2) → proceed with verified=false."""
        result = should_retry({"verified": False, "retry_count": 2})
        assert result == "pass"

    def test_initial_failure_returns_retry(self):
        """Initial failure (retry_count=0, before reasoning increments) → retry."""
        result = should_retry({"verified": False, "retry_count": 0})
        assert result == "retry"

    def test_verified_trumps_retry_count(self):
        """Even at high retry_count, verification passing means 'pass'."""
        result = should_retry({"verified": True, "retry_count": 5})
        assert result == "pass"

    def test_missing_keys_default(self):
        """Missing state keys use defaults: verified=False, retry_count=0."""
        result = should_retry({})
        assert result == "retry"
