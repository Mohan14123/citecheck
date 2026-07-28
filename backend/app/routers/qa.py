"""
Q&A Router for Legislative Intelligence Platform.

POST /v1/qa — Invokes the full LangGraph pipeline to answer
legal questions with verified citations.

This is the primary endpoint for the chat interface.
"""

import logging
import time

from fastapi import APIRouter, HTTPException, Header
from typing import Optional

from backend.app.models.schemas import QARequest, QACitation, QAResponse
from backend.app.graph.workflow import ainvoke_qa_pipeline
from backend.app.config import get_pipeline_config
from backend.app.cache import get_cached_response, set_cached_response

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/qa", response_model=QAResponse, tags=["Q&A"])
async def qa_endpoint(
    request: QARequest,
    x_llm_provider: Optional[str] = Header(None, alias="X-LLM-Provider"),
    x_llm_key: Optional[str] = Header(None, alias="X-LLM-Key")
):
    """
    Answer a legal question using the LangGraph RAG pipeline.

    Orchestrates the full pipeline:
    1. Intent classification (QA, Compliance, Amendment)
    2. Parallel hybrid retrieval (Qdrant + PostgreSQL + Neo4j)
    3. RRF fusion → Cross-encoder reranking
    4. LLM reasoning (Qwen3-30B-A3B)
    5. Deterministic citation verification (with retry loop)
    6. Confidence scoring and output formatting

    Args:
        request: QARequest with query and optional filters.

    Returns:
        QAResponse with verified answer, citations, confidence, and metadata.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    logger.info(f"QA request: '{request.query[:100]}...' (filters={request.filters})")

    config = get_pipeline_config()
    enable_cache = config.get("caching", {}).get("enable_retrieval_cache", False)

    if enable_cache:
        cached = get_cached_response(request.query, request.filters)
        if cached:
            logger.info(f"Cache hit for query: '{request.query[:50]}...'")
            cached.processing_metadata["cache_hit"] = True
            return cached

    start = time.time()

    provider = x_llm_provider or "ollama"
    api_key = x_llm_key or ""

    if provider != "ollama" and not api_key:
        raise HTTPException(
            status_code=401,
            detail=f"API key required for provider '{provider}'. "
            "Set the X-LLM-Key header with your API key.",
        )

    try:
        # Invoke the LangGraph pipeline
        result = await ainvoke_qa_pipeline(
            query=request.query,
            filters=request.filters,
            provider=provider,
            api_key=api_key
        )

        # Convert raw citation dicts to QACitation models
        citations = []
        for c in result.get("citations", []):
            citations.append(
                QACitation(
                    chunk_id=c.get("chunk_id", ""),
                    section_id=c.get("section_id", ""),
                    act_id=c.get("act_id", ""),
                    section_number=c.get("section_number"),
                    section_title=c.get("section_title"),
                    quote=c.get("quote"),
                    relevance_score=c.get("relevance_score"),
                )
            )

        elapsed = round((time.time() - start) * 1000, 1)
        metadata = result.get("processing_metadata", {})
        metadata["api_time_ms"] = elapsed

        response = QAResponse(
            query=request.query,
            intent=result.get("intent", "qa"),
            answer=result.get("answer", ""),
            citations=citations,
            verified=result.get("verified", False),
            confidence_score=result.get("confidence_score", 0.0),
            processing_metadata=metadata,
        )

        logger.info(
            f"QA response: {len(response.answer)} chars, "
            f"{len(response.citations)} citations, "
            f"verified={response.verified}, "
            f"confidence={response.confidence_score}, "
            f"{elapsed}ms"
        )

        if enable_cache:
            set_cached_response(request.query, response, request.filters)

        return response

    except Exception as e:
        elapsed = round((time.time() - start) * 1000, 1)
        logger.error(f"QA endpoint error after {elapsed}ms: {e}")
        raise HTTPException(
            status_code=500, detail=f"Pipeline execution failed: {str(e)}"
        )
