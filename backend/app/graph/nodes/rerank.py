"""
Cross-Encoder Reranking Node for LangGraph Pipeline.

Takes the top-20 RRF results and reranks them using BGE-Reranker-v2-m3
to produce the final top-6 context chunks for the LLM.

Wraps the existing RerankerAgent from reranker.py.
"""

import logging
import time

from backend.app.config import get_pipeline_config
from backend.app.graph.state import PipelineState
from backend.app.retrieval.reranker import get_reranker_agent

logger = logging.getLogger(__name__)


def rerank_node(state: PipelineState) -> dict:
    """
    LangGraph node: Cross-encoder reranking of RRF results.

    Takes rrf_results (top-20) and reranks them using BGE-Reranker-v2-m3
    to produce reranked_results (top-6) and context_chunks.

    Updates state with:
        - reranked_results: list[dict] (top-6 reranked chunks)
        - context_chunks: list[dict] (same as reranked_results, used by LLM)
    """
    rrf_results = state.get("rrf_results", [])
    query = state.get("query", "")

    start = time.time()

    if not rrf_results:
        logger.warning("No RRF results for reranking")
        return {"reranked_results": [], "context_chunks": []}

    # Read config
    pipeline_cfg = get_pipeline_config()
    reranking_cfg = pipeline_cfg.get("reranking", {})
    rerank_top_n = reranking_cfg.get("rerank_top_n", 6)

    if reranking_cfg.get("enable_reranker", True):
        reranker = get_reranker_agent()
        reranked = reranker.rerank(query, rrf_results, top_n=rerank_top_n)
    else:
        # Passthrough: just trim to top-N without reranking
        logger.info("Reranker disabled, using RRF top-N directly")
        reranked = rrf_results[:rerank_top_n]

    elapsed = round((time.time() - start) * 1000, 1)
    logger.info(
        f"Reranking: {len(rrf_results)} → {len(reranked)} chunks ({elapsed}ms)"
    )

    return {
        "reranked_results": reranked,
        "context_chunks": reranked,
    }
