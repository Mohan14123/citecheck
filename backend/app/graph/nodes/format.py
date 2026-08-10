"""Output Formatting Node for LangGraph Pipeline."""

import logging
import time

from backend.app.graph.scoring import compute_confidence
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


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
    confidence = compute_confidence(state)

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
