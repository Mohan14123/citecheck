"""Search router: hybrid retrieval with RRF fusion and cross-encoder reranking."""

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


from backend.app.retrieval.helpers import run_qdrant_search, run_postgres_search, run_neo4j_search


@router.post("/search", response_model=SearchResponse, tags=["Search"])
def search(
    request: SearchRequest,
    db: Session = Depends(get_db),
):
    """Hybrid search with RRF fusion and cross-encoder reranking."""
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

    qdrant_results = []
    pg_results = []

    if parallel:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {}

            if retrieval_cfg.get("enable_qdrant", True):
                futures["qdrant"] = executor.submit(
                    run_qdrant_search,
                    query,
                    rrf_top_n,
                    qdrant_filters or None,
                )

            # PostgreSQL always runs (it's the core data store)
            if retrieval_cfg.get("enable_postgres_fts", True):
                futures["postgres"] = executor.submit(
                    run_postgres_search,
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
            qdrant_results = run_qdrant_search(
                query, rrf_top_n, qdrant_filters or None
            )

        if retrieval_cfg.get("enable_postgres_fts", True):
            pg_results = run_postgres_search(
                query,
                rrf_top_n,
                db,
                act_id_filter,
                year_filter,
                chapter_filter,
            )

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
            neo4j_results = run_neo4j_search(
                list(seed_ids),
                max_hops=3,
                max_results=rrf_top_n,
            )

    result_lists = [r for r in [qdrant_results, pg_results, neo4j_results] if r]

    if not result_lists:
        return SearchResponse(
            query=query,
            results=[],
            total_results=0,
            processing_time_ms=round((time.time() - start_time) * 1000, 1),
        )

    merged = merge_results(result_lists, top_k=rrf_top_n)

    reranked = merged
    if reranking_cfg.get("enable_reranker", True) and merged:
        reranker = get_reranker_agent()
        reranked = reranker.rerank(query, merged, top_n=rerank_top_n)

    # Trim to requested top_k
    final_results = reranked[:top_k]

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
                provenance=r.get("provenance"),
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
