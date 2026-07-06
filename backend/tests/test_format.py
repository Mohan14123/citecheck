"""
Tests for backend.app.graph.nodes.format — Output Formatting Node.

Tests confidence scoring and metadata assembly.
"""

from backend.app.graph.nodes.format import _compute_confidence, format_node


class TestComputeConfidence:
    """Test the multi-signal confidence scoring function (CHG-008)."""

    def test_perfect_score(self, sample_pipeline_state):
        """Verified, 3+ citations, good reranker scores, all sources → high confidence."""
        state = sample_pipeline_state.copy()
        state["verified"] = True
        state["citations"] = [{"chunk_id": f"c{i}"} for i in range(4)]
        state["reranked_results"] = [{"reranker_score": 0.9} for _ in range(6)]
        state["qdrant_results"] = [{"x": 1}]
        state["postgres_results"] = [{"x": 1}]
        state["neo4j_results"] = [{"x": 1}]

        score = _compute_confidence(state)
        assert 0.8 <= score <= 1.0

    def test_unverified_reduces_score(self, sample_pipeline_state):
        """Unverified should significantly lower confidence."""
        verified_state = sample_pipeline_state.copy()
        verified_state["verified"] = True

        unverified_state = sample_pipeline_state.copy()
        unverified_state["verified"] = False
        unverified_state["invalid_citations"] = ["bad_id"]

        verified_score = _compute_confidence(verified_state)
        unverified_score = _compute_confidence(unverified_state)

        assert verified_score > unverified_score

    def test_no_citations_low_score(self):
        """No citations → low confidence."""
        state = {
            "verified": True,
            "citations": [],
            "reranked_results": [],
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
        }
        score = _compute_confidence(state)
        assert score < 0.6

    def test_single_source_reduces_diversity_signal(self, sample_pipeline_state):
        """Only one retrieval source → lower diversity component."""
        state = sample_pipeline_state.copy()
        state["verified"] = True
        state["qdrant_results"] = [{"x": 1}]
        state["postgres_results"] = []
        state["neo4j_results"] = []

        score = _compute_confidence(state)
        # Should lose 10% from missing 2 sources
        assert score < 1.0

    def test_score_bounded_0_to_1(self):
        """Score must always be in [0, 1]."""
        # Extreme case: everything perfect
        state = {
            "verified": True,
            "citations": [{"chunk_id": f"c{i}"} for i in range(10)],
            "reranked_results": [
                {"reranker_score": 2.0} for _ in range(6)
            ],  # Abnormally high
            "qdrant_results": [{"x": 1}],
            "postgres_results": [{"x": 1}],
            "neo4j_results": [{"x": 1}],
            "invalid_citations": [],
        }
        score = _compute_confidence(state)
        assert 0.0 <= score <= 1.0

    def test_empty_state(self):
        """Completely empty state → 0 confidence."""
        score = _compute_confidence({})
        assert score == 0.0


class TestFormatNode:
    """Test the format_node LangGraph function."""

    def test_basic_output(self, sample_pipeline_state):
        result = format_node(sample_pipeline_state)
        assert "confidence_score" in result
        assert "processing_metadata" in result
        assert isinstance(result["confidence_score"], float)

    def test_metadata_contains_required_fields(self, sample_pipeline_state):
        result = format_node(sample_pipeline_state)
        meta = result["processing_metadata"]

        assert "intent" in meta
        assert "retrieval_counts" in meta
        assert "citation_count" in meta
        assert "verified" in meta
        assert "retry_count" in meta
        assert "confidence_score" in meta
        assert "format_time_ms" in meta

    def test_retrieval_counts(self, sample_pipeline_state):
        result = format_node(sample_pipeline_state)
        counts = result["processing_metadata"]["retrieval_counts"]
        assert "qdrant" in counts
        assert "postgres" in counts
        assert "neo4j" in counts
        assert "rrf_merged" in counts
        assert "reranked" in counts

    def test_retry_count_not_negative(self):
        """Fix verification: retry_count should never be -1."""
        state = {
            "retry_count": 0,  # Before reasoning runs
            "verified": True,
            "citations": [],
            "reranked_results": [],
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
            "rrf_results": [],
            "invalid_citations": [],
            "processing_metadata": {},
        }
        result = format_node(state)
        assert result["processing_metadata"]["retry_count"] >= 0

    def test_retry_count_after_one_retry(self):
        """After one retry, retry_count in metadata should be 1."""
        state = {
            "retry_count": 2,  # reasoning ran twice: 0→1→2
            "verified": True,
            "citations": [],
            "reranked_results": [],
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
            "rrf_results": [],
            "invalid_citations": [],
            "processing_metadata": {},
        }
        result = format_node(state)
        assert result["processing_metadata"]["retry_count"] == 1
