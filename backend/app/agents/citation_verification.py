"""
Deterministic Citation Verification Agent for Legislative Intelligence Platform.

Implements the guardrail citation check using pure Python set-difference logic.
This ensures every chunk_id cited by the LLM was actually present in the
retrieved context window. Optionally verifies quoted text (CHG-009).

This is NOT an LLM call — it is a deterministic, Python-level verification.

Usage:
    from backend.app.agents.citation_verification import verify_citations
    result = verify_citations(citations, context_chunks)
    if not result.verified:
        print(f"Invalid citations: {result.invalid_ids}")
"""

import logging
from dataclasses import dataclass, field

from backend.app.config import get_pipeline_config

logger = logging.getLogger(__name__)


@dataclass
class VerificationResult:
    """Result of citation verification."""

    verified: bool
    invalid_ids: list[str] = field(default_factory=list)
    invalid_quotes: list[str] = field(default_factory=list)
    total_citations: int = 0
    valid_citations: int = 0


def verify_citations(
    citations: list[dict],
    context_chunks: list[dict],
) -> VerificationResult:
    """
    Verify that all LLM citations reference chunks present in the context.

    Performs two levels of verification:
    1. ID Verification: Every cited chunk_id must exist in context_chunks.
    2. Text Verification (CHG-009): If enabled, quoted text must appear
       in the corresponding chunk's text.

    Args:
        citations: List of citation dicts from LLM output.
                  Each must have at least "chunk_id".
                  Optionally includes "quote" for text verification.
        context_chunks: List of chunk dicts that were provided to the LLM.
                       Each must have "chunk_id" and "text".

    Returns:
        VerificationResult with verified status and details of failures.
    """
    if not citations:
        # No citations to verify — this is technically valid
        # but indicates the LLM didn't cite anything
        logger.info("No citations to verify (LLM produced no citations)")
        return VerificationResult(
            verified=True,
            total_citations=0,
            valid_citations=0,
        )

    # Build the set of valid context chunk IDs
    context_ids: set[str] = set()
    context_text_map: dict[str, str] = {}

    for chunk in context_chunks:
        chunk_id = chunk.get("chunk_id", "")
        if chunk_id:
            context_ids.add(chunk_id)
            context_text_map[chunk_id] = chunk.get("text", "")

    # Extract cited IDs
    cited_ids: set[str] = set()
    for citation in citations:
        chunk_id = citation.get("chunk_id", "")
        if chunk_id:
            cited_ids.add(chunk_id)

    # ── ID Verification ──────────────────────────────────────────
    # Core set-difference check: invalid = cited_ids - context_ids
    invalid_ids = list(cited_ids - context_ids)

    if invalid_ids:
        logger.warning(
            f"Citation verification FAILED: {len(invalid_ids)} invalid IDs "
            f"out of {len(cited_ids)} cited. "
            f"Invalid: {invalid_ids}"
        )

    # ── Text Verification (CHG-009) ──────────────────────────────
    invalid_quotes: list[str] = []
    pipeline_cfg = get_pipeline_config()
    citation_cfg = pipeline_cfg.get("citation", {})
    enable_text_verification = citation_cfg.get("enable_text_verification", True)

    if enable_text_verification:
        for citation in citations:
            chunk_id = citation.get("chunk_id", "")
            quote = citation.get("quote", "")

            # Skip if no quote or chunk_id is already invalid
            if not quote or not chunk_id or chunk_id in invalid_ids:
                continue

            # Check if the quoted text appears in the chunk
            chunk_text = context_text_map.get(chunk_id, "")
            if chunk_text and quote.strip():
                # Normalize whitespace for comparison
                normalized_quote = " ".join(quote.strip().split()).lower()
                normalized_text = " ".join(chunk_text.strip().split()).lower()

                if normalized_quote not in normalized_text:
                    # Check partial match (first 50 chars) for robustness
                    # LLMs sometimes slightly modify quotes
                    partial = normalized_quote[:50]
                    if len(partial) > 10 and partial not in normalized_text:
                        invalid_quotes.append(
                            f"chunk_id={chunk_id}: quote not found in text"
                        )
                        logger.warning(
                            f"Text verification failed for {chunk_id}: "
                            f"quote '{quote[:60]}...' not found in chunk text"
                        )

    # ── Result ───────────────────────────────────────────────────
    verified = len(invalid_ids) == 0 and len(invalid_quotes) == 0
    valid_count = len(cited_ids) - len(invalid_ids)

    result = VerificationResult(
        verified=verified,
        invalid_ids=invalid_ids,
        invalid_quotes=invalid_quotes,
        total_citations=len(cited_ids),
        valid_citations=valid_count,
    )

    if verified:
        logger.info(
            f"Citation verification PASSED: {valid_count}/{len(cited_ids)} "
            f"citations verified against {len(context_ids)} context chunks"
        )
    else:
        logger.warning(
            f"Citation verification result: verified={verified}, "
            f"invalid_ids={len(invalid_ids)}, invalid_quotes={len(invalid_quotes)}"
        )

    return result
