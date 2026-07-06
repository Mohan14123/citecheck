"""
Tests for backend.app.graph.state — PipelineState TypedDict validation.
"""

from backend.app.graph.state import Citation, PipelineState


class TestCitationTypedDict:
    """Verify Citation TypedDict can be constructed with expected fields."""

    def test_citation_with_all_fields(self):
        c: Citation = {
            "chunk_id": "companies_act_2013_s185_chunk_0",
            "section_id": "companies_act_2013_s185",
            "act_id": "companies_act_2013",
            "section_number": "185",
            "section_title": "Loan to directors",
            "quote": "No company shall...",
            "relevance_score": 0.95,
        }
        assert c["chunk_id"] == "companies_act_2013_s185_chunk_0"
        assert c["relevance_score"] == 0.95

    def test_citation_with_minimal_fields(self):
        """Citation uses total=False so all fields are optional."""
        c: Citation = {"chunk_id": "test_chunk"}
        assert c["chunk_id"] == "test_chunk"


class TestPipelineState:
    """Verify PipelineState TypedDict can be constructed incrementally."""

    def test_empty_state(self):
        """total=False allows empty initial state."""
        state: PipelineState = {}
        assert isinstance(state, dict)

    def test_initial_state(self):
        """The state created by invoke_qa_pipeline."""
        state: PipelineState = {
            "query": "What is section 185?",
            "filters": {},
            "retry_count": 0,
            "verified": False,
            "processing_metadata": {"start_time": 12345.0},
        }
        assert state["query"] == "What is section 185?"
        assert state["retry_count"] == 0

    def test_full_state(self, sample_pipeline_state):
        """A fully populated state dict."""
        state = sample_pipeline_state
        assert "query" in state
        assert "intent" in state
        assert "answer" in state
        assert "citations" in state
        assert "verified" in state
        assert isinstance(state["citations"], list)
