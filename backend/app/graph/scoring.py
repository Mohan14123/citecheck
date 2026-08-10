"""Shared scoring utilities for QA and analyzer pipelines."""

import logging
from typing import Any

from backend.app.config import get_pipeline_config

logger = logging.getLogger(__name__)

# Weight for each confidence signal, summing to 1.0
_VERIFICATION_WEIGHT = 0.40
_CITATION_WEIGHT = 0.20
_RERANKER_WEIGHT = 0.25
_SOURCE_DIVERSITY_WEIGHT = 0.15


def compute_confidence(
    state: dict[str, Any],
    *,
    citation_key: str = "citations",
    citation_threshold: int = 3,
) -> float:
    """Compute multi-signal confidence score (CHG-008).

    Combines four signals:
      1. Verification status (40%) — full credit if verified, partial if some valid
      2. Citation count (20%) — full credit at threshold, linear below
      3. Reranker scores (25%) — average of reranker_score across reranked_results
      4. Source diversity (15%) — how many of qdrant/postgres/neo4j returned data

    Args:
        state: Pipeline state dict (PipelineState or AnalyzerState).
        citation_key: State key holding the citation list (differs between pipelines).
        citation_threshold: Number of citations needed for full credit.

    Returns:
        Float clamped to [0.0, 1.0], rounded to 3 decimal places.
    """
    pipeline_cfg = get_pipeline_config()
    output_cfg = pipeline_cfg.get("output", {})

    if not output_cfg.get("enable_confidence_score", True):
        return 0.0

    score = 0.0

    # Signal 1: Verification status
    citations_list = state.get(citation_key, [])
    invalid_count = len(state.get("invalid_citations", []))
    total_citations = len(citations_list)

    if state.get("verified", False):
        score += _VERIFICATION_WEIGHT
    elif total_citations > 0 and invalid_count < total_citations:
        valid_ratio = (total_citations - invalid_count) / total_citations
        # Halved because verification failed overall
        score += _VERIFICATION_WEIGHT * valid_ratio * 0.5

    # Signal 2: Citation count
    if total_citations >= citation_threshold:
        score += _CITATION_WEIGHT
    elif total_citations >= 1:
        score += _CITATION_WEIGHT * (total_citations / citation_threshold)

    # Signal 3: Reranker scores
    reranked = state.get("reranked_results", [])
    if reranked:
        avg_reranker_score = sum(
            r.get("reranker_score", r.get("score", 0)) for r in reranked
        ) / len(reranked)
        score += _RERANKER_WEIGHT * min(avg_reranker_score, 1.0)

    # Signal 4: Source diversity
    source_count = sum(
        1
        for key in ("qdrant_results", "postgres_results", "neo4j_results")
        if state.get(key)
    )
    score += _SOURCE_DIVERSITY_WEIGHT * (source_count / 3.0)

    return round(min(score, 1.0), 3)


def build_citations_from_chunks(context_chunks: list[dict]) -> list[dict]:
    """Build a citation list from retrieved context chunks.

    Extracts the standard citation fields from each chunk dict.
    Used by both the QA format node and the analyzer format node.

    Args:
        context_chunks: List of chunk dicts with at least chunk_id, section_id,
            act_id, and optionally section_number, section_title, reranker_score.

    Returns:
        List of citation dicts ready for API response serialization.
    """
    citations = []
    for chunk in context_chunks:
        citations.append(
            {
                "chunk_id": chunk.get("chunk_id", ""),
                "section_id": chunk.get("section_id", ""),
                "act_id": chunk.get("act_id", ""),
                "section_number": chunk.get("section_number"),
                "section_title": chunk.get("section_title"),
                "relevance_score": chunk.get(
                    "reranker_score", chunk.get("score")
                ),
            }
        )
    return citations
