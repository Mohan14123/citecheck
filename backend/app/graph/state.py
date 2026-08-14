"""LangGraph PipelineState TypedDict shared across all nodes."""

from typing import Any, TypedDict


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

    query: str
    chat_history: list[dict[str, str]]
    filters: dict[str, Any]
    llm_provider: str
    llm_api_key: str

    intent: str
    rewritten_query: str

    qdrant_results: list[dict]
    postgres_results: list[dict]
    neo4j_results: list[dict]

    rrf_results: list[dict]
    reranked_results: list[dict]
    context_chunks: list[dict]

    llm_response: dict
    answer: str
    citations: list[Citation]

    retry_count: int
    verified: bool
    invalid_citations: list[str]
    invalid_quotes: list[str]

    confidence_score: float
    processing_metadata: dict[str, Any]
    error: str
