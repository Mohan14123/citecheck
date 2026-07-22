"""
Pydantic schemas for API request/response validation.

Covers:
  - Act CRUD schemas
  - Section CRUD schemas
  - Amendment CRUD schemas
  - Search request/response schemas
  - Health check response
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


# ============================================================
# Act Schemas
# ============================================================


class ActCreate(BaseModel):
    """Schema for creating a new Act."""

    id: str = Field(..., description="Slug identifier, e.g. 'companies_act_2013'")
    name: str = Field(..., description="Human-readable Act name")
    year: Optional[int] = Field(None, description="Year of enactment")
    ministry: Optional[str] = Field(None, description="Responsible ministry")
    status: str = Field("active", description="Act status: active, repealed, amended")
    source_url: Optional[str] = Field(None, description="URL to source document")


class ActResponse(BaseModel):
    """Schema for Act in API responses."""

    id: str
    name: str
    year: Optional[int] = None
    ministry: Optional[str] = None
    status: str
    source_url: Optional[str] = None
    created_at: Optional[datetime] = None
    section_count: Optional[int] = Field(
        None, description="Number of sections in this Act"
    )

    model_config = {"from_attributes": True}


# ============================================================
# Section Schemas
# ============================================================


class SectionCreate(BaseModel):
    """Schema for creating a new Section."""

    id: str = Field(
        ..., description="Deterministic section ID: sec_{act}_{num}_{chunk}"
    )
    act_id: str = Field(..., description="Parent Act identifier")
    parent_id: Optional[str] = Field(
        None, description="Parent section (for sub-sections)"
    )
    number: Optional[str] = Field(None, description="Section number, e.g. '185', '10A'")
    title: Optional[str] = Field(None, description="Section title text")
    full_text: str = Field(..., description="Complete section body text")
    effective_date: Optional[date] = None
    status: str = Field("active")
    chapter: Optional[str] = Field(
        None, description="Chapter context, e.g. 'CHAPTER XII'"
    )
    part: Optional[str] = Field(None, description="Part context, e.g. 'PART I'")


class SectionResponse(BaseModel):
    """Schema for Section in API responses."""

    id: str
    act_id: str
    parent_id: Optional[str] = None
    number: Optional[str] = None
    title: Optional[str] = None
    full_text: str
    effective_date: Optional[date] = None
    status: str
    chapter: Optional[str] = None
    part: Optional[str] = None

    model_config = {"from_attributes": True}


class SectionBrief(BaseModel):
    """Lightweight section representation for search results."""

    id: str
    act_id: str
    number: Optional[str] = None
    title: Optional[str] = None
    chapter: Optional[str] = None
    text_preview: Optional[str] = Field(
        None, description="First 200 chars of full_text"
    )

    model_config = {"from_attributes": True}


# ============================================================
# Amendment Schemas
# ============================================================


class AmendmentCreate(BaseModel):
    """Schema for creating an Amendment record."""

    id: str
    target_section_id: str
    amending_act_id: Optional[str] = None
    change_type: Optional[str] = Field(
        None, description="substitution | insertion | deletion | addition"
    )
    previous_text: Optional[str] = None
    amended_text: Optional[str] = None
    effective_date: Optional[date] = None


class AmendmentResponse(BaseModel):
    """Schema for Amendment in API responses."""

    id: str
    target_section_id: str
    amending_act_id: Optional[str] = None
    change_type: Optional[str] = None
    previous_text: Optional[str] = None
    amended_text: Optional[str] = None
    effective_date: Optional[date] = None

    model_config = {"from_attributes": True}


# ============================================================
# Search Schemas
# ============================================================


class SearchRequest(BaseModel):
    """Schema for search queries."""

    query: str = Field(..., min_length=1, description="Natural language search query")
    top_k: int = Field(10, ge=1, le=50, description="Number of results to return")
    filters: Optional[dict] = Field(
        None, description="Optional filters (act_id, year, etc.)"
    )


class SearchResult(BaseModel):
    """A single search result with relevance score."""

    chunk_id: str
    section_id: str
    act_id: str
    section_number: Optional[str] = None
    section_title: Optional[str] = None
    chapter: Optional[str] = None
    text: str
    score: float = Field(..., description="Relevance score (higher = more relevant)")
    source: str = Field(..., description="Retrieval source: qdrant | postgres | neo4j")
    reranker_score: Optional[float] = Field(
        None, description="Cross-encoder reranker score (if reranking enabled)"
    )
    provenance: Optional[dict] = Field(
        None, description="Provenance metadata (parser_version, source_file, ingestion_timestamp)"
    )


class SearchResponse(BaseModel):
    """Response containing ranked search results."""

    query: str
    results: list[SearchResult]
    total_results: int
    processing_time_ms: Optional[float] = None


# ============================================================
# Health Check
# ============================================================


class HealthResponse(BaseModel):
    """Health check response showing system component status."""

    status: str = Field(
        ..., description="Overall status: healthy | degraded | unhealthy"
    )
    database: str = Field(..., description="PostgreSQL connection status")
    qdrant: str = Field(..., description="Qdrant vector store status")
    neo4j: str = Field(..., description="Neo4j knowledge graph status")
    timestamp: datetime


# ============================================================
# Q&A Schemas (LangGraph Pipeline Output Contract)
# ============================================================


class QARequest(BaseModel):
    """Request schema for the Q&A endpoint."""

    query: str = Field(..., min_length=1, description="Natural language legal question")
    filters: Optional[dict] = Field(
        None, description="Optional metadata filters (act_id, year, chapter)"
    )


class QACitation(BaseModel):
    """A single verified citation from the LLM response."""

    chunk_id: str = Field(..., description="ID of the cited chunk from context")
    section_id: str = Field("", description="Parent section ID")
    act_id: str = Field("", description="Parent act ID")
    section_number: Optional[str] = Field(
        None, description="Section number, e.g. '185'"
    )
    section_title: Optional[str] = Field(None, description="Section title text")
    quote: Optional[str] = Field(
        None, description="Relevant quoted text from the section"
    )
    relevance_score: Optional[float] = Field(
        None, description="Reranker or retrieval score"
    )


class QAResponse(BaseModel):
    """
    Response schema for the Q&A endpoint.

    Implements the strict JSON output contract (rules.md §7):
    answer text, verified citations array, verified boolean, metadata.
    """

    query: str = Field(..., description="Original user query")
    intent: str = Field(
        ..., description="Classified intent: qa | compliance | amendment | search"
    )
    answer: str = Field(
        ..., description="LLM-generated answer based on retrieved context"
    )
    citations: list[QACitation] = Field(
        default_factory=list, description="Verified source citations"
    )
    verified: bool = Field(..., description="True if all citations passed verification")
    confidence_score: float = Field(
        ..., ge=0, le=1, description="Multi-signal confidence (0.0-1.0)"
    )
    processing_metadata: dict = Field(
        default_factory=dict, description="Timing, model, retrieval counts"
    )

# ============================================================
# Analyze Schemas (Document Analyzer)
# ============================================================


class AnalyzeRequest(BaseModel):
    """Request schema for Document Analyzer."""
    document_text: Optional[str] = Field(None, description="Raw text of the document")
    file: Optional[str] = Field(None, description="Stub for future file uploads (e.g. PDF)")


class Violation(BaseModel):
    """A specific legal violation found in the document."""
    act_id: str = Field(..., description="ID of the violated act")
    section: str = Field(..., description="Specific section violated")
    reason: str = Field(..., description="Explanation of why it is violated")
    penalty: str = Field(..., description="Penalty for the violation")


class AnalyzeResponse(BaseModel):
    """Response schema for Document Analyzer."""
    summary: str = Field(..., description="Simplified chunks of sentences summarizing the document")
    cause: str = Field(..., description="Primary cause or legal issue of the document")
    violations: list[Violation] = Field(default_factory=list, description="List of identified violations")
    processing_metadata: dict = Field(default_factory=dict, description="Metadata about the processing")
