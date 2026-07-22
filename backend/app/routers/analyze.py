import logging

from fastapi import APIRouter, HTTPException

from backend.app.models.schemas import AnalyzeRequest, AnalyzeResponse, Violation
from backend.app.graph.analyzer_workflow import ainvoke_analyzer_pipeline

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/analyze", response_model=AnalyzeResponse, tags=["Analyze"])
async def analyze_endpoint(request: AnalyzeRequest):
    """
    Analyze a legal document for violations.
    """
    if not request.document_text:
        raise HTTPException(status_code=400, detail="document_text is required.")
        
    try:
        result = await ainvoke_analyzer_pipeline(request.document_text)
        
        violations = []
        for v in result.get("violations", []):
            violations.append(Violation(
                act_id=v.get("act_id", "Unknown"),
                section=v.get("section", "Unknown"),
                reason=v.get("reason", "Unknown"),
                penalty=v.get("penalty", "Unknown")
            ))
            
        return AnalyzeResponse(
            summary=result.get("summary", ""),
            cause=result.get("cause", ""),
            violations=violations,
            processing_metadata=result.get("processing_metadata", {})
        )
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
