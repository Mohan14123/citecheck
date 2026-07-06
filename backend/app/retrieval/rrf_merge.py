"""
Reciprocal Rank Fusion (RRF) Merge for Legislative Intelligence Platform.

Combines ranked result lists from Qdrant, PostgreSQL, and Neo4j
into a single unified ranking. The RRF algorithm is a well-known
rank aggregation method that requires no parameter tuning.

Reference: Cormack, Clarke, Buettcher (2009) - Reciprocal Rank Fusion

Usage:
    from backend.app.retrieval.rrf_merge import merge_results
    merged = merge_results([qdrant_results, pg_results, neo4j_results], top_k=20)
"""

import logging
from typing import Optional

from backend.app.config import get_pipeline_config

logger = logging.getLogger(__name__)


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """
    Core RRF algorithm: merge multiple ranked ID lists into one.

    For each item, RRF score = sum over all lists of 1/(k + rank).
    Higher k values reduce the impact of high-ranking items.

    Args:
        ranked_lists: List of ranked ID lists (each ordered by relevance).
        k: RRF constant (default 60, standard value from literature).

    Returns:
        List of (id, score) tuples sorted by RRF score descending.
    """
    scores: dict[str, float] = {}
    for ranked_list in ranked_lists:
        for rank, item_id in enumerate(ranked_list, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


def _get_merge_key(result: dict) -> str:
    """
    Determine the merge key for a result dict.

    Qdrant results use chunk_id (chunk-level granularity).
    Neo4j results use section_id (section-level, no chunk text).
    PostgreSQL results use section_id (section-level).

    We prefer chunk_id when available. For Neo4j results that have
    synthetic chunk_ids (ending in _neo4j), we fall back to section_id
    to allow cross-source deduplication.
    """
    chunk_id = result.get("chunk_id", "")
    section_id = result.get("section_id", "")

    # Neo4j synthetic chunk_ids end with _neo4j or _neo4j_exp
    # Use section_id for cross-source dedup
    if chunk_id.endswith("_neo4j") or chunk_id.endswith("_neo4j_exp"):
        return section_id if section_id else chunk_id

    # Prefer chunk_id for Qdrant results, fall back to section_id
    return chunk_id if chunk_id else section_id


def merge_results(
    result_lists: list[list[dict]],
    top_k: int = 20,
    k: Optional[int] = None,
) -> list[dict]:
    """
    Merge multiple search result lists using Reciprocal Rank Fusion.

    Results from different sources are deduplicated using a smart merge key:
    chunk_id for Qdrant, section_id for Neo4j/PostgreSQL. When the same
    section appears from multiple sources, keeps the version with the
    longest text.

    Args:
        result_lists: List of result lists from different retrieval sources.
        top_k: Number of merged results to return.
        k: RRF constant. If None, reads from config.yaml → reranking.rrf_k.

    Returns:
        Merged and re-ranked list of result dicts with RRF scores.
    """
    if not result_lists:
        return []

    # Read RRF k from config if not specified
    if k is None:
        pipeline_cfg = get_pipeline_config()
        reranking_cfg = pipeline_cfg.get("reranking", {})
        k = reranking_cfg.get("rrf_k", 60)

    # Build ranked ID lists for RRF using smart merge keys
    ranked_id_lists: list[list[str]] = []
    for results in result_lists:
        ranked_id_lists.append([_get_merge_key(r) for r in results])

    # Run RRF
    rrf_scores = reciprocal_rank_fusion(ranked_id_lists, k=k)

    # Build a lookup of merge_key → best result dict
    # When same section appears in multiple sources, keep the one with
    # the longest text (Qdrant chunks have full text, Neo4j may not)
    best_result: dict[str, dict] = {}
    sources_by_key: dict[str, set] = {}

    for results in result_lists:
        for r in results:
            key = _get_merge_key(r)
            source = r.get("source", "unknown")

            # Track all sources
            if key not in sources_by_key:
                sources_by_key[key] = set()
            sources_by_key[key].add(source)

            # Keep result with longest text
            if key not in best_result or len(r.get("text", "")) > len(
                best_result[key].get("text", "")
            ):
                best_result[key] = r.copy()

    # Assemble merged results with RRF scores
    merged = []
    for merge_key, rrf_score in rrf_scores[:top_k]:
        if merge_key not in best_result:
            continue

        result = best_result[merge_key].copy()
        result["score"] = rrf_score
        result["source"] = "+".join(sorted(sources_by_key.get(merge_key, {"unknown"})))
        merged.append(result)

    logger.info(
        f"RRF merge: {sum(len(r) for r in result_lists)} total results "
        f"→ {len(merged)} merged (from {len(result_lists)} sources, k={k})"
    )

    return merged
