"""
Parallel Hybrid Retrieval Node for LangGraph Pipeline.

Executes Qdrant (semantic), PostgreSQL (keyword), and Neo4j (structural)
retrieval simultaneously using ThreadPoolExecutor. Respects config toggles
to skip disabled retrieval sources.

CHG-005: Asynchronous Parallel Retrieval
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.config import get_pipeline_config
from backend.app.database import SessionLocal
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


def _run_qdrant(query: str, top_k: int, filters: Optional[dict]) -> list[dict]:
    """Execute Qdrant semantic search (thread-safe)."""
    try:
        from backend.app.retrieval.qdrant_search import get_qdrant_agent

        agent = get_qdrant_agent()
        results = agent.search(query=query, top_k=top_k, filters=filters)
        logger.info(f"  Qdrant: {len(results)} results")
        return results
    except Exception as e:
        logger.error(f"  Qdrant search failed: {e}")
        return []


def _run_postgres(
    query: str,
    top_k: int,
    act_id_filter: Optional[str],
    year_filter: Optional[int],
    chapter_filter: Optional[str],
) -> list[dict]:
    """Execute PostgreSQL keyword search with its own session (thread-safe)."""
    try:
        from backend.app.retrieval.postgres_search import get_postgres_agent

        agent = get_postgres_agent()
        # Create a dedicated session for this thread
        db: Session = SessionLocal()
        try:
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
        finally:
            db.close()
    except Exception as e:
        logger.error(f"  PostgreSQL search failed: {e}")
        return []


def _run_neo4j(seed_ids: list[str], max_hops: int, max_results: int) -> list[dict]:
    """Execute Neo4j structural search (thread-safe)."""
    try:
        from backend.app.retrieval.neo4j_search import get_neo4j_agent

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


def retrieval_node(state: PipelineState) -> dict:
    """
    LangGraph node: Parallel hybrid retrieval across all three sources.

    Uses the rewritten_query (if available from CHG-006) or falls back
    to the original query. Respects all config.yaml retrieval toggles.

    Updates state with:
        - qdrant_results: list[dict]
        - postgres_results: list[dict]
        - neo4j_results: list[dict]
    """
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

    qdrant_results = []
    pg_results = []
    neo4j_results = []

    # ── Phase 1: Qdrant + PostgreSQL (parallel or sequential) ──
    if parallel:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {}

            if retrieval_cfg.get("enable_qdrant", True):
                futures["qdrant"] = executor.submit(
                    _run_qdrant,
                    query,
                    rrf_top_n,
                    qdrant_filters or None,
                )

            if retrieval_cfg.get("enable_postgres_fts", True):
                futures["postgres"] = executor.submit(
                    _run_postgres,
                    query,
                    rrf_top_n,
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
        if retrieval_cfg.get("enable_qdrant", True):
            qdrant_results = _run_qdrant(query, rrf_top_n, qdrant_filters or None)

        if retrieval_cfg.get("enable_postgres_fts", True):
            pg_results = _run_postgres(
                query,
                rrf_top_n,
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
            neo4j_results = _run_neo4j(
                list(seed_ids), max_hops=3, max_results=rrf_top_n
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
