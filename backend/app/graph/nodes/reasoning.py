"""
LLM Reasoning Node for LangGraph Pipeline.

Calls Qwen3-30B-A3B via Ollama to generate a structured answer
with citations from the assembled context window. Uses intent-specific
prompt templates (CHG-015) for QA, compliance, and amendment queries.

Handles both initial generation and retry generation (with strict
reprimand prompt when citations are invalid).
"""

import logging
import time

from backend.app.agents.reasoning import get_reasoner
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


async def reasoning_node(state: PipelineState) -> dict:
    """
    LangGraph node: LLM reasoning and answer generation.

    Assembles the context window from reranked chunks and calls
    Qwen3-30B-A3B via Ollama to generate a structured JSON answer
    with citations.

    On retry (retry_count > 0), includes a reprimand prompt listing
    the invalid citations from the previous attempt.

    Updates state with:
        - llm_response: dict (raw parsed LLM output)
        - answer: str (extracted answer text)
        - citations: list[dict] (extracted citation objects)
        - retry_count: int (incremented if retrying)
        - processing_metadata: dict (updated with LLM timing info)
    """
    query = state.get("query", "")
    intent = state.get("intent", "qa")
    context_chunks = state.get("context_chunks", [])
    retry_count = state.get("retry_count", 0)
    invalid_citations = state.get("invalid_citations", [])
    metadata = state.get("processing_metadata", {})

    start = time.time()

    if not context_chunks:
        logger.warning("No context chunks for reasoning, returning empty answer")
        return {
            "answer": "No relevant legal sections were found for this query.",
            "citations": [],
            "llm_response": {},
            "verified": False,
            "processing_metadata": {
                **metadata,
                "llm_time_ms": 0,
                "no_context": True,
            },
        }

    # Build retry context if this is a retry attempt
    retry_context = None
    if retry_count > 0 and invalid_citations:
        retry_context = {"invalid_ids": invalid_citations}
        logger.info(
            f"Reasoning retry #{retry_count}: reprimanding for "
            f"{len(invalid_citations)} invalid citations"
        )

    # Call the LLM
    reasoner = get_reasoner()
    result = await reasoner.generate(
        query=query,
        context_chunks=context_chunks,
        intent=intent,
        retry_context=retry_context,
        provider=state.get("llm_provider"),
        api_key=state.get("llm_api_key"),
    )

    elapsed = round((time.time() - start) * 1000, 1)

    # Extract structured fields
    answer = result.get("answer", "")
    citations = result.get("citations", [])

    # Enrich citations with chunk metadata from context
    context_map = {c["chunk_id"]: c for c in context_chunks if "chunk_id" in c}
    enriched_citations = []
    for citation in citations:
        chunk_id = citation.get("chunk_id", "")
        chunk_meta = context_map.get(chunk_id, {})

        enriched_citations.append(
            {
                "chunk_id": chunk_id,
                "section_id": chunk_meta.get("section_id", ""),
                "act_id": chunk_meta.get("act_id", ""),
                "section_number": chunk_meta.get("section_number", ""),
                "section_title": chunk_meta.get("section_title", ""),
                "quote": citation.get("quote", ""),
                "relevance_score": chunk_meta.get(
                    "reranker_score", chunk_meta.get("score", 0.0)
                ),
            }
        )

    # Update metadata
    updated_metadata = {
        **metadata,
        "llm_time_ms": result.get("generation_time_ms", elapsed),
        "llm_model": result.get("model", ""),
        "llm_retry": retry_count,
    }

    logger.info(
        f"Reasoning complete: {len(answer)} chars, "
        f"{len(enriched_citations)} citations ({elapsed}ms, "
        f"retry={retry_count})"
    )

    return {
        "llm_response": result,
        "answer": answer,
        "citations": enriched_citations,
        "retry_count": retry_count + 1,
        "processing_metadata": updated_metadata,
    }
