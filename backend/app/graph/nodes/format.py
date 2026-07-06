"""
Output Formatting Node for LangGraph Pipeline.

Packages the final pipeline state into the API response format.
Computes confidence score from multiple signals (CHG-008) and
assembles processing metadata.
"""

import logging
import time

from backend.app.config import get_pipeline_config
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


def _compute_confidence(state: PipelineState) -> float:
    """
    Compute multi-signal confidence score (CHG-008).

    Combines signals from:
    1. Verification status (verified = high confidence boost)
    2. Number of citations (more = higher confidence)
    3. Reranker scores (higher = better retrieval quality)
    4. Number of retrieval sources that returned results

    Returns:
        Float between 0.0 and 1.0.
    """
    pipeline_cfg = get_pipeline_config()
    output_cfg = pipeline_cfg.get("output", {})

    if not output_cfg.get("enable_confidence_score", True):
        return 0.0

    score = 0.0

    # Signal 1: Verification status (40% weight)
    if state.get("verified", False):
        score += 0.40
    else:
        # Partial credit if there are any valid citations
        invalid_count = len(state.get("invalid_citations", []))
        total_citations = len(state.get("citations", []))
        if total_citations > 0 and invalid_count < total_citations:
            valid_ratio = (total_citations - invalid_count) / total_citations
            score += 0.40 * valid_ratio * 0.5  # Halved because verification failed

    # Signal 2: Citation count (20% weight)
    citation_count = len(state.get("citations", []))
    if citation_count >= 3:
        score += 0.20
    elif citation_count >= 1:
        score += 0.20 * (citation_count / 3.0)

    # Signal 3: Reranker scores (25% weight)
    reranked = state.get("reranked_results", [])
    if reranked:
        avg_reranker_score = sum(
            r.get("reranker_score", r.get("score", 0)) for r in reranked
        ) / len(reranked)
        # Normalize — reranker scores are typically 0-1 after normalization
        score += 0.25 * min(avg_reranker_score, 1.0)

    # Signal 4: Source diversity (15% weight)
    source_count = 0
    if state.get("qdrant_results"):
        source_count += 1
    if state.get("postgres_results"):
        source_count += 1
    if state.get("neo4j_results"):
        source_count += 1
    score += 0.15 * (source_count / 3.0)

    return round(min(score, 1.0), 3)


def format_node(state: PipelineState) -> dict:
    """
    LangGraph node: Format final output.

    Assembles the response from pipeline state including:
    - Confidence score computation
    - Processing metadata with timing info
    - Final answer and citation formatting

    Updates state with:
        - confidence_score: float (0.0 to 1.0)
        - processing_metadata: dict (comprehensive metadata)
    """
    start = time.time()
    metadata = state.get("processing_metadata", {})

    # Compute confidence score (CHG-008)
    confidence = _compute_confidence(state)

    # Build comprehensive processing metadata
    qdrant_count = len(state.get("qdrant_results", []))
    pg_count = len(state.get("postgres_results", []))
    neo4j_count = len(state.get("neo4j_results", []))
    rrf_count = len(state.get("rrf_results", []))
    reranked_count = len(state.get("reranked_results", []))
    citation_count = len(state.get("citations", []))

    final_metadata = {
        **metadata,
        "intent": state.get("intent", "qa"),
        "retrieval_counts": {
            "qdrant": qdrant_count,
            "postgres": pg_count,
            "neo4j": neo4j_count,
            "rrf_merged": rrf_count,
            "reranked": reranked_count,
        },
        "citation_count": citation_count,
        "verified": state.get("verified", False),
        "invalid_citations_count": len(state.get("invalid_citations", [])),
        "retry_count": max(
            0, state.get("retry_count", 0) - 1
        ),  # Clamp to 0; reasoning increments before format runs
        "confidence_score": confidence,
    }

    elapsed = round((time.time() - start) * 1000, 1)
    final_metadata["format_time_ms"] = elapsed

    logger.info(
        f"Output formatted: confidence={confidence}, "
        f"verified={state.get('verified', False)}, "
        f"citations={citation_count}"
    )

    return {
        "confidence_score": confidence,
        "processing_metadata": final_metadata,
    }
