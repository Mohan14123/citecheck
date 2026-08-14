"""LangGraph node: parallel hybrid retrieval (Qdrant + PostgreSQL + Neo4j)."""

import asyncio
import logging
import time
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.config import get_pipeline_config
from backend.app.database import SessionLocal
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


from backend.app.retrieval.helpers import run_qdrant_search, run_postgres_search, run_neo4j_search


async def retrieval_node(state: PipelineState) -> dict:
    """LangGraph node: Parallel hybrid retrieval across all three sources."""
    # Use rewritten query if available (CHG-006), else original
    query = state.get("rewritten_query") or state.get("query", "")
    filters = state.get("filters", {})

    if not query.strip():
        logger.warning("No query for retrieval, returning empty results")
        return {
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
        }

    start = time.time()

    # Read config
    pipeline_cfg = get_pipeline_config()
    retrieval_cfg = pipeline_cfg.get("retrieval", {})
    reranking_cfg = pipeline_cfg.get("reranking", {})
    parallel = retrieval_cfg.get("parallel_retrieval", True)
    rrf_top_n = reranking_cfg.get("rrf_top_n", 20)

    # Extract metadata filters (CHG-004)
    act_id_filter = filters.get("act_id")
    year_filter = filters.get("year")
    chapter_filter = filters.get("chapter")

    if year_filter is not None:
        try:
            year_filter = int(year_filter)
        except (ValueError, TypeError):
            year_filter = None

    # Build Qdrant-compatible filters
    qdrant_filters = {}
    if act_id_filter:
        qdrant_filters["act_id"] = act_id_filter
    if year_filter:
        qdrant_filters["year"] = year_filter
    if chapter_filter:
        qdrant_filters["chapter"] = chapter_filter

    logger.info(
        f"Retrieval: '{query[:80]}...' (parallel={parallel}, filters={filters})"
    )

    qdrant_results: list[dict] = []
    pg_results: list[dict] = []
    neo4j_results: list[dict] = []

    # ── Phase 1: Qdrant + PostgreSQL (Parallel or sequential retrieval) ──
    if parallel:
        tasks = []
        task_names = []

        if retrieval_cfg.get("enable_qdrant", True):
            tasks.append(
                asyncio.to_thread(run_qdrant_search, query, rrf_top_n, qdrant_filters or None)
            )
            task_names.append("qdrant")

        if retrieval_cfg.get("enable_postgres_fts", True):
            tasks.append(
                asyncio.to_thread(
                    run_postgres_search,
                    query,
                    rrf_top_n,
                    None,
                    act_id_filter,
                    year_filter,
                    chapter_filter,
                )
            )
            task_names.append("postgres")

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for name, result in zip(task_names, results):
            if isinstance(result, BaseException):
                logger.error(f"  {name} task failed: {result}")
            elif name == "qdrant" and isinstance(result, list):
                qdrant_results = result
            elif name == "postgres" and isinstance(result, list):
                pg_results = result
    else:
        if retrieval_cfg.get("enable_qdrant", True):
            qdrant_results = run_qdrant_search(query, rrf_top_n, qdrant_filters or None)

        if retrieval_cfg.get("enable_postgres_fts", True):
            pg_results = run_postgres_search(
                query,
                rrf_top_n,
                None,
                act_id_filter,
                year_filter,
                chapter_filter,
            )

    # ── Phase 2: Neo4j structural search using seed IDs from Phase 1 ──
    if retrieval_cfg.get("enable_neo4j", True):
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
            neo4j_results = await asyncio.to_thread(
                run_neo4j_search, list(seed_ids), 2, rrf_top_n
            )

    elapsed = round((time.time() - start) * 1000, 1)
    logger.info(
        f"Retrieval complete: qdrant={len(qdrant_results)}, "
        f"pg={len(pg_results)}, neo4j={len(neo4j_results)} ({elapsed}ms)"
    )

    return {
        "qdrant_results": qdrant_results,
        "postgres_results": pg_results,
        "neo4j_results": neo4j_results,
    }
