"""
Tests for backend.app.graph.nodes.rerank — Cross-Encoder Reranking Node.

The reranker is disabled in test config (enable_reranker: false),
so these tests verify passthrough behavior.
"""

from unittest.mock import patch


from backend.app.graph.nodes.rerank import rerank_node


class TestRerankNode:
    """Test the reranking LangGraph node."""

    def test_empty_rrf_results(self):
        """No RRF results → empty reranked outputs."""
        result = rerank_node({"rrf_results": [], "query": "test"})
        assert result == {"reranked_results": [], "context_chunks": []}

    def test_reranker_disabled_passthrough(self):
        """When reranker is disabled (test default), passes through top-N directly."""
        rrf_results = [
            {"chunk_id": f"c{i}", "text": f"text{i}", "score": 1.0 - i * 0.1}
            for i in range(10)
        ]
        # Mock the reranker import to prevent loading heavy models
        with patch("backend.app.graph.nodes.rerank.get_reranker_agent"):
            result = rerank_node(
                {
                    "rrf_results": rrf_results,
                    "query": "test query",
                }
            )
        # rerank_top_n defaults to 6 — passthrough mode just slices
        assert len(result["reranked_results"]) == 6
        assert len(result["context_chunks"]) == 6
        # Should be the first 6 (passthrough mode, no reordering)
        assert result["reranked_results"][0]["chunk_id"] == "c0"

    def test_output_keys(self):
        """Node must return both reranked_results and context_chunks."""
        with patch("backend.app.graph.nodes.rerank.get_reranker_agent"):
            result = rerank_node(
                {
                    "rrf_results": [{"chunk_id": "c1", "text": "t1"}],
                    "query": "q",
                }
            )
        assert "reranked_results" in result
        assert "context_chunks" in result
        assert result["reranked_results"] == result["context_chunks"]

    def test_fewer_results_than_top_n(self):
        """When fewer results than top-N, returns all available."""
        rrf_results = [
            {"chunk_id": "c1", "text": "t1"},
            {"chunk_id": "c2", "text": "t2"},
        ]
        with patch("backend.app.graph.nodes.rerank.get_reranker_agent"):
            result = rerank_node(
                {
                    "rrf_results": rrf_results,
                    "query": "q",
                }
            )
        assert len(result["reranked_results"]) == 2
