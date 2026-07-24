"""
LangGraph Workflow for the Legislative Intelligence Platform.

Wires all node functions into a StateGraph with conditional edges
for intent dispatch and the citation verification retry loop.

The graph flow:
    Entry → intent → [query_rewrite] → retrieval → fusion → rerank
        → reasoning → verify
            ├── PASS → format → END
            ├── FAIL & retry=0 → reasoning (retry) → verify → ...
            └── FAIL & retry=1 → format (verified=false) → END

Usage:
    from backend.app.graph.workflow import build_qa_graph, invoke_qa_pipeline
    result = invoke_qa_pipeline("What is the penalty for loans to directors?")
"""

import logging
import time
from typing import Any, Optional

from langgraph.graph import StateGraph, END

from backend.app.config import get_pipeline_config
from backend.app.graph.state import PipelineState

# Import all node functions
from backend.app.graph.nodes.intent import intent_node
from backend.app.graph.nodes.retrieval import retrieval_node
from backend.app.graph.nodes.fusion import fusion_node
from backend.app.graph.nodes.rerank import rerank_node
from backend.app.graph.nodes.reasoning import reasoning_node
from backend.app.graph.nodes.verify import verify_node, should_retry
from backend.app.graph.nodes.format import format_node

logger = logging.getLogger(__name__)


# ── Optional Query Rewriting Node ────────────────────────────


async def query_rewrite_node(state: PipelineState) -> dict:
    """
    Optional LangGraph node: Rewrite query for better retrieval (CHG-006).

    Only active when config.yaml → query.enable_query_rewriting is true.
    Default is false (per user decision to defer latency).
    """
    pipeline_cfg = get_pipeline_config()
    query_cfg = pipeline_cfg.get("query", {})

    if not query_cfg.get("enable_query_rewriting", False):
        # Passthrough: use original query
        return {"rewritten_query": state.get("query", "")}

    query = state.get("query", "")
    intent = state.get("intent", "qa")

    try:
        from backend.app.agents.reasoning import get_reasoner

        reasoner = get_reasoner()
        rewritten = await reasoner.rewrite_query(query, intent)
        return {"rewritten_query": rewritten}
    except Exception as e:
        logger.error(f"Query rewriting failed: {e}, using original")
        return {"rewritten_query": query}


# ── Graph Builder ────────────────────────────────────────────


def build_qa_graph() -> Any:
    """
    Build and compile the LangGraph StateGraph for the Q&A pipeline.

    Returns:
        Compiled LangGraph ready for invocation.
    """
    logger.info("Building LangGraph Q&A pipeline...")

    graph = StateGraph(PipelineState)

    # ── Add Nodes ────────────────────────────────────────────
    # Node names must NOT collide with PipelineState keys (LangGraph v0.4+)
    graph.add_node("classify_intent", intent_node)
    graph.add_node("query_rewrite", query_rewrite_node)
    graph.add_node("retrieval", retrieval_node)
    graph.add_node("fusion", fusion_node)
    graph.add_node("rerank", rerank_node)
    graph.add_node("reasoning", reasoning_node)
    graph.add_node("verify_citations", verify_node)
    graph.add_node("format_output", format_node)

    # ── Set Entry Point ──────────────────────────────────────
    graph.set_entry_point("classify_intent")

    # ── Add Edges (Linear Flow) ──────────────────────────────
    # classify_intent → query_rewrite → retrieval → fusion → rerank → reasoning → verify_citations
    graph.add_edge("classify_intent", "query_rewrite")
    graph.add_edge("query_rewrite", "retrieval")
    graph.add_edge("retrieval", "fusion")
    graph.add_edge("fusion", "rerank")
    graph.add_edge("rerank", "reasoning")
    graph.add_edge("reasoning", "verify_citations")

    # ── Conditional Edge: Citation Retry Loop ────────────────
    # After verification, either:
    #   "pass"  → format_output → END
    #   "retry" → reasoning (loop back for one retry)
    graph.add_conditional_edges(
        "verify_citations",
        should_retry,
        {
            "pass": "format_output",
            "retry": "reasoning",
        },
    )

    # ── Format → END ─────────────────────────────────────────
    graph.add_edge("format_output", END)

    # ── Compile ──────────────────────────────────────────────
    compiled = graph.compile()
    logger.info("LangGraph Q&A pipeline compiled successfully")

    return compiled


# ── Module-level Singleton ───────────────────────────────────

_compiled_graph = None


def get_qa_graph() -> Any:
    """Get or create the singleton compiled QA graph."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_qa_graph()
    return _compiled_graph


async def ainvoke_qa_pipeline(
    query: str,
    filters: Optional[dict[str, Any]] = None,
    provider: str = "groq",
    api_key: str = "",
) -> dict[str, Any]:
    """
    Invoke the full Q&A pipeline with a user query.

    This is the main entry point for running the LangGraph pipeline.
    Used by the QA router and can be called directly for testing.

    Args:
        query: Natural language legal question.
        filters: Optional metadata filters (act_id, year, chapter, etc.).
        provider: LLM provider (groq, openai, etc).
        api_key: User's API key.

    Returns:
        Dict containing: query, intent, answer, citations, verified,
        confidence_score, processing_metadata, error.
    """
    start = time.time()

    graph = get_qa_graph()

    # Build initial state
    initial_state: PipelineState = {
        "query": query,
        "filters": filters or {},
        "llm_provider": provider,
        "llm_api_key": api_key,
        "retry_count": 0,
        "verified": False,
        "processing_metadata": {
            "start_time": time.time(),
        },
    }

    logger.info(f"Invoking QA pipeline: '{query[:80]}...' (filters={filters})")

    try:
        # Run the graph
        final_state = await graph.ainvoke(initial_state)

        elapsed = round((time.time() - start) * 1000, 1)

        # Update total time in metadata
        metadata = final_state.get("processing_metadata", {})
        metadata["total_time_ms"] = elapsed

        result = {
            "query": query,
            "intent": final_state.get("intent", "qa"),
            "answer": final_state.get("answer", ""),
            "citations": final_state.get("citations", []),
            "verified": final_state.get("verified", False),
            "confidence_score": final_state.get("confidence_score", 0.0),
            "processing_metadata": metadata,
        }

        logger.info(
            f"QA pipeline complete: {elapsed}ms, "
            f"verified={result['verified']}, "
            f"confidence={result['confidence_score']}, "
            f"citations={len(result['citations'])}"
        )

        return result

    except Exception as e:
        elapsed = round((time.time() - start) * 1000, 1)
        logger.error(f"QA pipeline failed after {elapsed}ms: {e}")

        return {
            "query": query,
            "intent": "qa",
            "answer": f"An error occurred while processing your question: {str(e)}",
            "citations": [],
            "verified": False,
            "confidence_score": 0.0,
            "processing_metadata": {
                "total_time_ms": elapsed,
                "error": str(e),
            },
        }
