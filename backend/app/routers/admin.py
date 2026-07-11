"""
Admin Router for Legislative Intelligence Platform.

POST /v1/admin/ingest — Triggers the asynchronous ingestion pipeline.
"""

import subprocess
import logging
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

logger = logging.getLogger(__name__)

router = APIRouter()

class AdminIngestRequest(BaseModel):
    file_path: str = Field(..., description="Path to markdown/pdf file")
    act_id: str = Field(..., description="Slug ID of the act")
    act_name: str = Field(..., description="Full name of the act")
    year: int = Field(..., description="Enactment year")

class AdminIngestResponse(BaseModel):
    status: str
    message: str

def run_ingest_pipeline(request: AdminIngestRequest):
    """Runs the ingestion pipeline in a background thread."""
    cmd = [
        "python", "ingestion/run_ingestion.py",
        "--file", request.file_path,
        "--act-id", request.act_id,
        "--act-name", request.act_name,
        "--year", str(request.year)
    ]
    logger.info(f"Triggering background ingestion: {' '.join(cmd)}")
    try:
        subprocess.Popen(cmd)
    except Exception as e:
        logger.error(f"Failed to trigger ingestion: {e}")

@router.post("/ingest", response_model=AdminIngestResponse)
def trigger_ingest(request: AdminIngestRequest, bg_tasks: BackgroundTasks):
    """
    Trigger the asynchronous ingestion pipeline.
    Returns immediately while processing happens in the background.
    """
    bg_tasks.add_task(run_ingest_pipeline, request)
    return AdminIngestResponse(
        status="accepted",
        message=f"Ingestion pipeline started in background for act_id={request.act_id}"
    )
