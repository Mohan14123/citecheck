"""
LangGraph Pipeline State for the Legislative Intelligence Platform.

Defines the TypedDict that flows through every node in the StateGraph.
Each node reads from and writes to this shared state object.

The state captures the full lifecycle of a query:
  Input → Intent → Retrieval → Fusion → Reranking → Reasoning → Verification → Output
"""

from typing import Any, Optional, TypedDict


class Citation(TypedDict, total=False):
    """A single citation from the LLM response."""
    chunk_id: str
    section_id: str
    act_id: str
    section_number: str
    section_title: str
    quote: str
    relevance_score: float


class PipelineState(TypedDict, total=False):
    """
    Core state object for the LangGraph RAG pipeline.

    Every node in the StateGraph reads from and writes to this TypedDict.
    Fields are optional (total=False) so nodes can incrementally build state.
    """

    # ── Input ────────────────────────────────────────────────────
    query: str                           # Original user query
    filters: dict[str, Any]              # Metadata filters (act_id, year, chapter, etc.)

    # ── Intent Classification ────────────────────────────────────
    intent: str                          # "qa" | "compliance" | "amendment" | "search"
    rewritten_query: str                 # Optimized retrieval query (CHG-006)

    # ── Retrieval Results ────────────────────────────────────────
    qdrant_results: list[dict]           # Raw Qdrant semantic search hits
    postgres_results: list[dict]         # Raw PostgreSQL keyword search hits
    neo4j_results: list[dict]            # Raw Neo4j structural traversal hits

    # ── Fusion & Reranking ───────────────────────────────────────
    rrf_results: list[dict]              # Merged RRF results (top-20)
    reranked_results: list[dict]         # Cross-encoder filtered (top-6)
    context_chunks: list[dict]           # Final context chunks for LLM

    # ── Generation ───────────────────────────────────────────────
    llm_response: dict                   # Raw LLM JSON output
    answer: str                          # Extracted answer text
    citations: list[Citation]            # Extracted citation objects

    # ── Verification ─────────────────────────────────────────────
    retry_count: int                     # Number of LLM retries (max 1)
    verified: bool                       # Citation verification passed
    invalid_citations: list[str]         # Chunk IDs that failed verification
    invalid_quotes: list[str]            # Quotes that don't match chunk text

    # ── Output ───────────────────────────────────────────────────
    confidence_score: float              # Multi-signal confidence (CHG-008)
    processing_metadata: dict[str, Any]  # Timing, sources, model info
    error: str                           # Error message if pipeline fails
