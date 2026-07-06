"""
Tests for backend.app.graph.nodes.fusion — RRF Fusion Node.
"""

from backend.app.graph.nodes.fusion import fusion_node


class TestFusionNode:
    """Test the RRF fusion LangGraph node."""

    def test_empty_results(self):
        """No results from any source → empty rrf_results."""
        state = {
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
        }
        result = fusion_node(state)
        assert result == {"rrf_results": []}

    def test_single_source_results(self):
        """Results from only Qdrant → should still produce merged list."""
        state = {
            "qdrant_results": [
                {"chunk_id": "c1", "text": "text1", "score": 0.9, "source": "qdrant"},
                {"chunk_id": "c2", "text": "text2", "score": 0.8, "source": "qdrant"},
            ],
            "postgres_results": [],
            "neo4j_results": [],
        }
        result = fusion_node(state)
        assert len(result["rrf_results"]) == 2
        assert result["rrf_results"][0]["chunk_id"] == "c1"

    def test_multi_source_merge(self):
        """Results from all three sources get merged via RRF."""
        state = {
            "qdrant_results": [
                {"chunk_id": "c1", "text": "text1", "score": 0.9, "source": "qdrant"},
            ],
            "postgres_results": [
                {
                    "chunk_id": "c2",
                    "section_id": "s2",
                    "text": "text2",
                    "score": 0.8,
                    "source": "postgres",
                },
            ],
            "neo4j_results": [
                {
                    "chunk_id": "c3_neo4j",
                    "section_id": "s3",
                    "text": "text3",
                    "score": 0.7,
                    "source": "neo4j",
                },
            ],
        }
        result = fusion_node(state)
        assert len(result["rrf_results"]) == 3

    def test_deduplication(self):
        """Same chunk_id from multiple sources gets deduplicated."""
        state = {
            "qdrant_results": [
                {
                    "chunk_id": "c1",
                    "text": "long text here",
                    "score": 0.9,
                    "source": "qdrant",
                },
            ],
            "postgres_results": [
                {"chunk_id": "c1", "text": "short", "score": 0.8, "source": "postgres"},
            ],
            "neo4j_results": [],
        }
        result = fusion_node(state)
        assert len(result["rrf_results"]) == 1
        # Should keep the version with longer text
        assert result["rrf_results"][0]["text"] == "long text here"

    def test_missing_state_keys(self):
        """Handles missing keys gracefully via .get() defaults."""
        result = fusion_node({})
        assert result == {"rrf_results": []}
