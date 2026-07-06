"""
RRF Fusion Node for LangGraph Pipeline.

Merges results from Qdrant, PostgreSQL, and Neo4j using Reciprocal Rank Fusion.
Wraps the existing merge_results() function from rrf_merge.py.
"""

import logging
import time

from backend.app.config import get_pipeline_config
from backend.app.graph.state import PipelineState
from backend.app.retrieval.rrf_merge import merge_results

logger = logging.getLogger(__name__)


def fusion_node(state: PipelineState) -> dict:
    """
    LangGraph node: RRF Fusion of multi-source retrieval results.

    Reads qdrant_results, postgres_results, neo4j_results from state
    and merges them into a single ranked list using Reciprocal Rank Fusion.

    Updates state with:
        - rrf_results: list[dict] (top-20 merged results)
    """
    qdrant_results = state.get("qdrant_results", [])
    postgres_results = state.get("postgres_results", [])
    neo4j_results = state.get("neo4j_results", [])

    start = time.time()

    # Read top-N from config
    pipeline_cfg = get_pipeline_config()
    reranking_cfg = pipeline_cfg.get("reranking", {})
    rrf_top_n = reranking_cfg.get("rrf_top_n", 20)

    # Collect non-empty result lists
    result_lists = [
        r for r in [qdrant_results, postgres_results, neo4j_results]
        if r
    ]

    if not result_lists:
        logger.warning("No retrieval results for RRF fusion")
        return {"rrf_results": []}

    merged = merge_results(result_lists, top_k=rrf_top_n)

    elapsed = round((time.time() - start) * 1000, 1)
    total_input = sum(len(r) for r in result_lists)
    logger.info(
        f"RRF fusion: {total_input} input → {len(merged)} merged ({elapsed}ms)"
    )

    return {"rrf_results": merged}
