"""
Compliance Router for Legislative Intelligence Platform.

POST /v1/compliance/extract — Extracts obligations, penalties, and deadlines.
"""

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, Field
from typing import Optional, List

from backend.app.graph.workflow import ainvoke_qa_pipeline

router = APIRouter()


class ComplianceRequest(BaseModel):
    query: str = Field(..., description="Query for compliance extraction")
    chat_history: Optional[List[dict]] = Field(
        default_factory=list, description="Previous chat messages"
    )
    filters: Optional[dict] = None


class ComplianceResponse(BaseModel):
    query: str
    answer: str = Field(default="")
    citations: List[dict] = Field(default_factory=list)
    verified: bool = Field(default=False)
    processing_metadata: dict = Field(default_factory=dict)


@router.post("/extract", response_model=ComplianceResponse)
async def extract_compliance(
    request: ComplianceRequest,
    x_llm_provider: Optional[str] = Header(None, alias="X-LLM-Provider"),
    x_llm_key: Optional[str] = Header(None, alias="X-LLM-Key"),
):
    """
    Extracts compliance obligations using the LangGraph pipeline.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    provider = x_llm_provider or "ollama"
    api_key = x_llm_key or ""

    # Invoke pipeline with compliance query
    result = await ainvoke_qa_pipeline(
        query=request.query,
        filters=request.filters,
        provider=provider,
        api_key=api_key,
        chat_history=request.chat_history,
    )

    return ComplianceResponse(
        query=request.query,
        answer=result.get("answer", ""),
        citations=result.get("citations", []),
        verified=result.get("verified", False),
        processing_metadata=result.get("processing_metadata", {}),
    )
