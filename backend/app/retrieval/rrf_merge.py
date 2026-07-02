"""
Reciprocal Rank Fusion (RRF) Merge for Legislative Intelligence Platform.

Combines ranked result lists from FAISS, PostgreSQL, and NetworkX
into a single unified ranking. The RRF algorithm is a well-known
rank aggregation method that requires no parameter tuning.

Reference: Cormack, Clarke, Buettcher (2009) - Reciprocal Rank Fusion

Usage:
    from backend.app.retrieval.rrf_merge import merge_results
    merged = merge_results([faiss_results, pg_results, graph_results], top_k=10)
"""

import logging
from typing import Optional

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


def merge_results(
    result_lists: list[list[dict]],
    top_k: int = 10,
    k: int = 60,
) -> list[dict]:
    """
    Merge multiple search result lists using Reciprocal Rank Fusion.

    Each result dict must have a 'section_id' key used as the merge key.
    Results from different sources are deduplicated by section_id,
    keeping the highest-scoring version of each.

    Args:
        result_lists: List of result lists from different retrieval sources.
        top_k: Number of merged results to return.
        k: RRF constant.

    Returns:
        Merged and re-ranked list of result dicts with RRF scores.
    """
    if not result_lists:
        return []

    # Build ranked ID lists for RRF
    ranked_id_lists: list[list[str]] = []
    for results in result_lists:
        ranked_id_lists.append([r["section_id"] for r in results])

    # Run RRF
    rrf_scores = reciprocal_rank_fusion(ranked_id_lists, k=k)

    # Build a lookup of section_id → best result dict
    # When same section appears in multiple sources, keep the one with
    # the longest text (usually from FAISS which has the actual chunk text)
    best_result: dict[str, dict] = {}
    sources_by_id: dict[str, set] = {}

    for results in result_lists:
        for r in results:
            sid = r["section_id"]
            source = r.get("source", "unknown")

            # Track all sources
            if sid not in sources_by_id:
                sources_by_id[sid] = set()
            sources_by_id[sid].add(source)

            # Keep result with longest text
            if sid not in best_result or len(r.get("text", "")) > len(best_result[sid].get("text", "")):
                best_result[sid] = r.copy()

    # Assemble merged results with RRF scores
    merged = []
    for section_id, rrf_score in rrf_scores[:top_k]:
        if section_id not in best_result:
            continue

        result = best_result[section_id].copy()
        result["score"] = rrf_score
        result["source"] = "+".join(sorted(sources_by_id.get(section_id, {"unknown"})))
        merged.append(result)

    logger.info(
        f"RRF merge: {sum(len(r) for r in result_lists)} total results "
        f"→ {len(merged)} merged (from {len(result_lists)} sources)"
    )

    return merged
