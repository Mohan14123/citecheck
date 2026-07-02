"""
Search Router for Legislative Intelligence Platform.

POST /v1/search — Orchestrates hybrid retrieval across all three sources
(FAISS semantic, PostgreSQL keyword, NetworkX graph) and merges results
using Reciprocal Rank Fusion.

This is the core search endpoint that powers the frontend search page.
"""

import logging
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.schemas import SearchRequest, SearchResult, SearchResponse
from backend.app.retrieval.faiss_search import get_faiss_agent
from backend.app.retrieval.postgres_search import get_postgres_agent
from backend.app.retrieval.graph_search import get_graph_agent
from backend.app.retrieval.rrf_merge import merge_results

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/search", response_model=SearchResponse, tags=["Search"])
def search(
    request: SearchRequest,
    db: Session = Depends(get_db),
):
    """
    Hybrid search across legislative documents.

    Runs three retrieval sources in sequence:
    1. FAISS semantic search (dense vector similarity)
    2. PostgreSQL tsvector keyword search (exact legal terms)
    3. NetworkX graph traversal (structurally related sections)

    Results are merged using Reciprocal Rank Fusion (RRF).

    Args:
        request: SearchRequest with query, top_k, and optional filters.
        db: Database session (injected).

    Returns:
        SearchResponse with ranked results, scores, and processing time.
    """
    start_time = time.time()

    query = request.query
    top_k = request.top_k
    act_id_filter = request.filters.get("act_id") if request.filters else None

    logger.info(f"Search: '{query}' (top_k={top_k}, filter={act_id_filter})")

    # --- Source 1: FAISS Semantic Search ---
    faiss_results = []
    try:
        faiss_agent = get_faiss_agent()
        faiss_results = faiss_agent.search(
            query=query,
            top_k=top_k * 2,  # Over-fetch for RRF merge
            act_id_filter=act_id_filter,
        )
        logger.info(f"  FAISS: {len(faiss_results)} results")
    except FileNotFoundError:
        logger.warning("  FAISS: index not found, skipping")
    except Exception as e:
        logger.error(f"  FAISS search failed: {e}")

    # --- Source 2: PostgreSQL Keyword Search ---
    pg_results = []
    try:
        pg_agent = get_postgres_agent()
        pg_results = pg_agent.search(
            query=query,
            db=db,
            top_k=top_k * 2,
            act_id_filter=act_id_filter,
        )
        logger.info(f"  PostgreSQL: {len(pg_results)} results")
    except Exception as e:
        logger.error(f"  PostgreSQL search failed: {e}")

    # --- Source 3: NetworkX Graph Traversal ---
    graph_results = []
    try:
        # Use section IDs from FAISS + PG as seeds for graph traversal
        seed_ids = set()
        for r in faiss_results[:5]:
            seed_ids.add(r["section_id"])
        for r in pg_results[:5]:
            seed_ids.add(r["section_id"])

        if seed_ids:
            graph_agent = get_graph_agent()
            graph_results = graph_agent.search(
                seed_section_ids=list(seed_ids),
                max_hops=2,
                max_results=top_k,
            )
            logger.info(f"  Graph: {len(graph_results)} results from {len(seed_ids)} seeds")
    except FileNotFoundError:
        logger.warning("  Graph: file not found, skipping")
    except Exception as e:
        logger.error(f"  Graph search failed: {e}")

    # --- Merge with RRF ---
    result_lists = [r for r in [faiss_results, pg_results, graph_results] if r]

    if not result_lists:
        return SearchResponse(
            query=query,
            results=[],
            total_results=0,
            processing_time_ms=round((time.time() - start_time) * 1000, 1),
        )

    merged = merge_results(result_lists, top_k=top_k)

    # Convert to response schema
    search_results = []
    for r in merged:
        search_results.append(SearchResult(
            chunk_id=r["chunk_id"],
            section_id=r["section_id"],
            act_id=r["act_id"],
            section_number=r.get("section_number"),
            section_title=r.get("section_title"),
            chapter=r.get("chapter"),
            text=r["text"],
            score=r["score"],
            source=r["source"],
        ))

    processing_time = round((time.time() - start_time) * 1000, 1)
    logger.info(f"  Total: {len(search_results)} results in {processing_time}ms")

    return SearchResponse(
        query=query,
        results=search_results,
        total_results=len(search_results),
        processing_time_ms=processing_time,
    )
