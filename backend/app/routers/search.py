"""
Search Router for Legislative Intelligence Platform.

POST /v1/search — Orchestrates hybrid retrieval across all three enterprise
sources (Qdrant semantic, PostgreSQL keyword, Neo4j structural), merges
results using Reciprocal Rank Fusion, and reranks with BGE-Reranker-v2-m3.

This is the core search endpoint that powers the frontend search page.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.config import get_pipeline_config
from backend.app.database import get_db
from backend.app.models.schemas import SearchRequest, SearchResult, SearchResponse
from backend.app.retrieval.qdrant_search import get_qdrant_agent
from backend.app.retrieval.postgres_search import get_postgres_agent
from backend.app.retrieval.neo4j_search import get_neo4j_agent
from backend.app.retrieval.reranker import get_reranker_agent
from backend.app.retrieval.rrf_merge import merge_results

logger = logging.getLogger(__name__)

router = APIRouter()


def _run_qdrant_search(query: str, top_k: int, filters: Optional[dict]) -> list[dict]:
    """Execute Qdrant semantic search (thread-safe)."""
    try:
        agent = get_qdrant_agent()
        results = agent.search(query=query, top_k=top_k, filters=filters)
        logger.info(f"  Qdrant: {len(results)} results")
        return results
    except Exception as e:
        logger.error(f"  Qdrant search failed: {e}")
        return []


def _run_postgres_search(
    query: str,
    top_k: int,
    db: Session,
    act_id_filter: Optional[str],
    year_filter: Optional[int],
    chapter_filter: Optional[str],
) -> list[dict]:
    """Execute PostgreSQL keyword search (thread-safe)."""
    try:
        agent = get_postgres_agent()
        results = agent.search(
            query=query,
            db=db,
            top_k=top_k,
            act_id_filter=act_id_filter,
            year_filter=year_filter,
            chapter_filter=chapter_filter,
        )
        logger.info(f"  PostgreSQL: {len(results)} results")
        return results
    except Exception as e:
        logger.error(f"  PostgreSQL search failed: {e}")
        return []


def _run_neo4j_search(
    seed_ids: list[str], max_hops: int, max_results: int
) -> list[dict]:
    """Execute Neo4j structural search (thread-safe)."""
    try:
        agent = get_neo4j_agent()
        results = agent.search(
            seed_section_ids=seed_ids,
            max_hops=max_hops,
            max_results=max_results,
        )
        logger.info(f"  Neo4j: {len(results)} results from {len(seed_ids)} seeds")
        return results
    except Exception as e:
        logger.error(f"  Neo4j search failed: {e}")
        return []


@router.post("/search", response_model=SearchResponse, tags=["Search"])
def search(
    request: SearchRequest,
    db: Session = Depends(get_db),
):
    """
    Hybrid search across legislative documents.

    Runs three retrieval sources (optionally in parallel):
    1. Qdrant semantic search (BGE-M3 dense vector similarity)
    2. PostgreSQL tsvector keyword search (exact legal terms)
    3. Neo4j Cypher graph traversal (structurally related sections)

    Results are merged using Reciprocal Rank Fusion (RRF) and
    reranked with BGE-Reranker-v2-m3 cross-encoder.

    Args:
        request: SearchRequest with query, top_k, and optional filters.
        db: Database session (injected).

    Returns:
        SearchResponse with ranked results, scores, and processing time.
    """
    start_time = time.time()

    query = request.query
    top_k = request.top_k
    filters = request.filters or {}

    # Extract metadata filters (CHG-004)
    act_id_filter = filters.get("act_id")
    year_filter = filters.get("year")
    chapter_filter = filters.get("chapter")

    # Coerce year to int if present
    if year_filter is not None:
        try:
            year_filter = int(year_filter)
        except (ValueError, TypeError):
            year_filter = None

    logger.info(
        f"Search: '{query}' (top_k={top_k}, "
        f"filters={{act_id={act_id_filter}, year={year_filter}, chapter={chapter_filter}}})"
    )

    # Read pipeline config
    pipeline_cfg = get_pipeline_config()
    retrieval_cfg = pipeline_cfg.get("retrieval", {})
    reranking_cfg = pipeline_cfg.get("reranking", {})
    parallel = retrieval_cfg.get("parallel_retrieval", True)

    rrf_top_n = reranking_cfg.get("rrf_top_n", 20)
    rerank_top_n = reranking_cfg.get("rerank_top_n", 6)

    # Build Qdrant-compatible filters dict
    qdrant_filters = {}
    if act_id_filter:
        qdrant_filters["act_id"] = act_id_filter
    if year_filter:
        qdrant_filters["year"] = year_filter
    if chapter_filter:
        qdrant_filters["chapter"] = chapter_filter

    # ── Phase 1: Qdrant + PostgreSQL retrieval (parallel or sequential) ──
    qdrant_results = []
    pg_results = []

    if parallel:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {}

            if retrieval_cfg.get("enable_qdrant", True):
                futures["qdrant"] = executor.submit(
                    _run_qdrant_search,
                    query,
                    rrf_top_n,
                    qdrant_filters or None,
                )

            # PostgreSQL always runs (it's the core data store)
            if retrieval_cfg.get("enable_postgres_fts", True):
                futures["postgres"] = executor.submit(
                    _run_postgres_search,
                    query,
                    rrf_top_n,
                    db,
                    act_id_filter,
                    year_filter,
                    chapter_filter,
                )

            for key, future in futures.items():
                try:
                    result = future.result(timeout=30)
                    if key == "qdrant":
                        qdrant_results = result
                    elif key == "postgres":
                        pg_results = result
                except Exception as e:
                    logger.error(f"  {key} future failed: {e}")
    else:
        # Sequential execution
        if retrieval_cfg.get("enable_qdrant", True):
            qdrant_results = _run_qdrant_search(
                query, rrf_top_n, qdrant_filters or None
            )

        if retrieval_cfg.get("enable_postgres_fts", True):
            pg_results = _run_postgres_search(
                query,
                rrf_top_n,
                db,
                act_id_filter,
                year_filter,
                chapter_filter,
            )

    # ── Phase 2: Neo4j structural search using seed IDs from Phase 1 ──
    neo4j_results = []
    if retrieval_cfg.get("enable_neo4j", True):
        # Collect seed section IDs from Qdrant + PG results
        seed_ids = set()
        for r in qdrant_results[:5]:
            sid = r.get("section_id")
            if sid:
                seed_ids.add(sid)
        for r in pg_results[:5]:
            sid = r.get("section_id")
            if sid:
                seed_ids.add(sid)

        if seed_ids:
            neo4j_results = _run_neo4j_search(
                list(seed_ids),
                max_hops=3,
                max_results=rrf_top_n,
            )

    # ── Phase 3: RRF Merge ──
    result_lists = [r for r in [qdrant_results, pg_results, neo4j_results] if r]

    if not result_lists:
        return SearchResponse(
            query=query,
            results=[],
            total_results=0,
            processing_time_ms=round((time.time() - start_time) * 1000, 1),
        )

    merged = merge_results(result_lists, top_k=rrf_top_n)

    # ── Phase 4: Cross-Encoder Reranking ──
    reranked = merged
    if reranking_cfg.get("enable_reranker", True) and merged:
        reranker = get_reranker_agent()
        reranked = reranker.rerank(query, merged, top_n=rerank_top_n)

    # Trim to requested top_k
    final_results = reranked[:top_k]

    # ── Convert to response schema ──
    search_results = []
    for r in final_results:
        search_results.append(
            SearchResult(
                chunk_id=r["chunk_id"],
                section_id=r["section_id"],
                act_id=r["act_id"],
                section_number=r.get("section_number"),
                section_title=r.get("section_title"),
                chapter=r.get("chapter"),
                text=r["text"],
                score=r["score"],
                source=r["source"],
                reranker_score=r.get("reranker_score"),
            )
        )

    processing_time = round((time.time() - start_time) * 1000, 1)
    logger.info(f"  Total: {len(search_results)} results in {processing_time}ms")

    return SearchResponse(
        query=query,
        results=search_results,
        total_results=len(search_results),
        processing_time_ms=processing_time,
    )
