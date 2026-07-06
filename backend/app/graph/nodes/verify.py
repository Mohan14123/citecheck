"""
Citation Verification Node for LangGraph Pipeline.

The deterministic guardrail that verifies every LLM citation exists
in the provided context window. Uses pure Python set-difference logic.

This node is the key to preventing hallucinated citations — it creates
the conditional routing decision for the retry loop.

Rules (from docs/rules.md):
  - invalid = cited_ids - context_ids
  - If invalid is NOT empty AND retry_count == 0 → loop back to reasoning
  - If invalid is NOT empty AND retry_count == 1 → proceed with verified=false
"""

import logging
import time

from backend.app.agents.citation_verification import verify_citations
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


def verify_node(state: PipelineState) -> dict:
    """
    LangGraph node: Deterministic citation verification.

    Compares LLM-cited chunk_ids against the context chunk_ids
    using set-difference logic. Optionally verifies quoted text (CHG-009).

    Updates state with:
        - verified: bool (True if all citations are valid)
        - invalid_citations: list[str] (chunk IDs that failed)
        - invalid_quotes: list[str] (quotes that don't match)
    """
    citations = state.get("citations", [])
    context_chunks = state.get("context_chunks", [])

    start = time.time()

    result = verify_citations(citations, context_chunks)

    elapsed = round((time.time() - start) * 1000, 1)

    if result.verified:
        logger.info(
            f"Citation verification PASSED: "
            f"{result.valid_citations}/{result.total_citations} "
            f"valid ({elapsed}ms)"
        )
    else:
        retry_count = state.get("retry_count", 0)
        logger.warning(
            f"Citation verification FAILED: "
            f"invalid_ids={result.invalid_ids}, "
            f"invalid_quotes={result.invalid_quotes}, "
            f"retry_count={retry_count} ({elapsed}ms)"
        )

    return {
        "verified": result.verified,
        "invalid_citations": result.invalid_ids,
        "invalid_quotes": result.invalid_quotes,
    }


def should_retry(state: PipelineState) -> str:
    """
    LangGraph conditional edge function: decide whether to retry.

    Returns:
        "retry" — if verification failed and retry_count <= 1
                   (routes back to reasoning node)
        "pass"  — if verification passed or retry exhausted
                   (routes to format node)
    """
    verified = state.get("verified", False)
    retry_count = state.get("retry_count", 0)

    if verified:
        logger.info("Verification passed → proceeding to format")
        return "pass"

    # retry_count is incremented AFTER reasoning runs, so:
    # retry_count=1 means first attempt done, can retry once
    # retry_count=2 means retry already done, must proceed
    if retry_count <= 1:
        logger.info(
            f"Verification failed, retry_count={retry_count} → retrying"
        )
        return "retry"
    else:
        logger.warning(
            f"Verification failed after retry, retry_count={retry_count} → "
            f"proceeding with verified=false"
        )
        return "pass"
