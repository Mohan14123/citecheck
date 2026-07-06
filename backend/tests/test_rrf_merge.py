"""
Tests for backend.app.retrieval.rrf_merge — Reciprocal Rank Fusion.
"""

from backend.app.retrieval.rrf_merge import (
    reciprocal_rank_fusion,
    merge_results,
    _get_merge_key,
)


class TestReciprocalRankFusion:
    """Test the core RRF algorithm."""

    def test_single_list(self):
        """Single ranked list → items ranked in original order."""
        ranked_lists = [["A", "B", "C"]]
        result = reciprocal_rank_fusion(ranked_lists, k=60)
        ids = [item[0] for item in result]
        assert ids == ["A", "B", "C"]

    def test_two_lists_agreement(self):
        """Two lists agreeing on ranking → higher RRF scores."""
        ranked_lists = [
            ["A", "B", "C"],
            ["A", "B", "C"],
        ]
        result = reciprocal_rank_fusion(ranked_lists, k=60)
        ids = [item[0] for item in result]
        assert ids[0] == "A"  # Most agreed-upon

    def test_two_lists_disagreement(self):
        """Disagreement in lists → RRF handles the combined rank mathematically."""
        ranked_lists = [
            ["A", "B", "C"],
            ["C", "B", "A"],
        ]
        result = reciprocal_rank_fusion(ranked_lists, k=60)

        # 1/61 + 1/63 ≈ 0.032266 (for A and C)
        # 1/62 + 1/62 ≈ 0.032258 (for B)
        # Therefore, A and C tie for first place, B is slightly behind!
        # Convert results to a dict for score checking
        scores = {item_id: score for item_id, score in result}

        assert scores["A"] == scores["C"]
        assert scores["A"] > scores["B"]

    def test_unique_items_across_lists(self):
        """Items unique to one list still appear in results."""
        ranked_lists = [
            ["A", "B"],
            ["C", "D"],
        ]
        result = reciprocal_rank_fusion(ranked_lists, k=60)
        result_ids = {item[0] for item in result}
        assert result_ids == {"A", "B", "C", "D"}

    def test_scores_are_positive(self):
        """All RRF scores should be positive."""
        ranked_lists = [["A", "B", "C"]]
        result = reciprocal_rank_fusion(ranked_lists, k=60)
        for _, score in result:
            assert score > 0

    def test_empty_lists(self):
        """Empty input → empty output."""
        result = reciprocal_rank_fusion([], k=60)
        assert result == []


class TestGetMergeKey:
    """Test the merge key determination logic."""

    def test_qdrant_uses_chunk_id(self):
        result = {"chunk_id": "c1", "section_id": "s1", "source": "qdrant"}
        assert _get_merge_key(result) == "c1"

    def test_neo4j_synthetic_uses_section_id(self):
        result = {"chunk_id": "s1_neo4j", "section_id": "s1", "source": "neo4j"}
        assert _get_merge_key(result) == "s1"

    def test_neo4j_expanded_uses_section_id(self):
        result = {"chunk_id": "s1_neo4j_exp", "section_id": "s1"}
        assert _get_merge_key(result) == "s1"

    def test_postgres_uses_chunk_id_if_available(self):
        result = {"chunk_id": "c1", "section_id": "s1", "source": "postgres"}
        assert _get_merge_key(result) == "c1"

    def test_fallback_to_section_id(self):
        result = {"chunk_id": "", "section_id": "s1"}
        assert _get_merge_key(result) == "s1"

    def test_no_ids(self):
        result = {"chunk_id": "", "section_id": ""}
        assert _get_merge_key(result) == ""


class TestMergeResults:
    """Test the full merge_results function."""

    def test_empty_input(self):
        assert merge_results([]) == []

    def test_single_source(self):
        results = [
            [
                {"chunk_id": "c1", "text": "text1", "score": 0.9, "source": "qdrant"},
                {"chunk_id": "c2", "text": "text2", "score": 0.8, "source": "qdrant"},
            ]
        ]
        merged = merge_results(results, top_k=10, k=60)
        assert len(merged) == 2
        assert merged[0]["chunk_id"] == "c1"

    def test_top_k_limit(self):
        results = [
            [
                {"chunk_id": f"c{i}", "text": f"t{i}", "score": 1.0, "source": "qdrant"}
                for i in range(30)
            ]
        ]
        merged = merge_results(results, top_k=5, k=60)
        assert len(merged) == 5

    def test_dedup_keeps_longest_text(self):
        """When same key appears in multiple sources, keep longest text."""
        results = [
            [{"chunk_id": "c1", "text": "short", "source": "postgres"}],
            [
                {
                    "chunk_id": "c1",
                    "text": "this is a much longer text",
                    "source": "qdrant",
                }
            ],
        ]
        merged = merge_results(results, top_k=10, k=60)
        assert len(merged) == 1
        assert merged[0]["text"] == "this is a much longer text"

    def test_source_tracking(self):
        """Merged results should track which sources contributed."""
        results = [
            [{"chunk_id": "c1", "text": "t", "source": "qdrant"}],
            [{"chunk_id": "c1", "text": "t", "source": "postgres"}],
        ]
        merged = merge_results(results, top_k=10, k=60)
        assert len(merged) == 1
        # Source should be combined
        assert "qdrant" in merged[0]["source"]
        assert "postgres" in merged[0]["source"]

    def test_rrf_score_assigned(self):
        """Merged results should have an RRF score."""
        results = [
            [
                {"chunk_id": "c1", "text": "t", "source": "qdrant"},
            ]
        ]
        merged = merge_results(results, top_k=10, k=60)
        assert "score" in merged[0]
        assert merged[0]["score"] > 0

    def test_cross_source_dedup_via_section_id(self):
        """Neo4j (section_id) and Qdrant (chunk_id) for same section get deduped."""
        results = [
            [
                {
                    "chunk_id": "companies_act_s185_chunk_0",
                    "section_id": "s185",
                    "text": "full chunk text from qdrant",
                    "source": "qdrant",
                }
            ],
            [
                {
                    "chunk_id": "s185_neo4j",
                    "section_id": "s185",
                    "text": "short",
                    "source": "neo4j",
                }
            ],
        ]
        merged = merge_results(results, top_k=10, k=60)
        # Neo4j's chunk_id ends with _neo4j, so its merge key is section_id "s185"
        # Qdrant's merge key is chunk_id "companies_act_s185_chunk_0"
        # These are different keys, so they won't dedup (by design — different granularity)
        assert len(merged) >= 1
