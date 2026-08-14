"""
Admin Router for Legislative Intelligence Platform.

POST /v1/admin/ingest — Triggers the asynchronous ingestion pipeline.
"""

import subprocess
import logging
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from typing import Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.models.db_models import Section
from backend.app.config import get_settings
from qdrant_client import QdrantClient
from neo4j import GraphDatabase

logger = logging.getLogger(__name__)
settings = get_settings()

router = APIRouter()


@router.get("/stats", tags=["Admin"])
def get_system_stats(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Get comprehensive system statistics for the admin dashboard.
    """
    stats = {}

    # 1. PostgreSQL (Acts & Sections)
    try:
        total_sections = db.query(func.count(Section.id)).scalar()

        # Group by act_id
        acts_query = (
            db.query(Section.act_id, func.count(Section.id).label("count"))
            .group_by(Section.act_id)
            .all()
        )

        acts_stats = [
            {"act_id": act.act_id, "sections": act.count} for act in acts_query
        ]

        stats["database"] = {"total_sections": total_sections, "acts": acts_stats}
    except Exception as e:
        logger.error(f"Failed to get PG stats: {e}")
        stats["database"] = {"error": str(e)}

    # 2. Qdrant (Vector Store)
    try:
        qdrant = QdrantClient(url=settings.QDRANT_URL, timeout=5)
        collection_info = qdrant.get_collection(settings.QDRANT_COLLECTION)
        stats["qdrant"] = {
            "collection": settings.QDRANT_COLLECTION,
            "vectors_count": collection_info.points_count,
            "status": collection_info.status,
        }
    except Exception as e:
        logger.error(f"Failed to get Qdrant stats: {e}")
        stats["qdrant"] = {"error": str(e)}

    # 3. Neo4j (Knowledge Graph)
    try:
        driver = GraphDatabase.driver(
            settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
        )
        with driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) as nodes")
            record = result.single()
            nodes = record["nodes"] if record else 0

            result_edges = session.run("MATCH ()-[r]->() RETURN count(r) as edges")
            record_edges = result_edges.single()
            edges = record_edges["edges"] if record_edges else 0

        stats["neo4j"] = {"nodes": nodes, "edges": edges}
    except Exception as e:
        logger.error(f"Failed to get Neo4j stats: {e}")
        stats["neo4j"] = {"error": str(e)}

    # 4. Cache Stats
    try:
        from backend.app.cache import get_cache_stats

        stats["cache"] = get_cache_stats()
    except Exception as e:
        stats["cache"] = {"error": str(e)}

    return stats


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
        "python",
        "ingestion/run_ingestion.py",
        "--file",
        request.file_path,
        "--act-id",
        request.act_id,
        "--act-name",
        request.act_name,
        "--year",
        str(request.year),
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
        message=f"Ingestion pipeline started in background for act_id={request.act_id}",
    )


# --- Cache Management ---


@router.get("/cache/stats", tags=["Admin"])
def get_cache_statistics():
    """
    Get statistics for the semantic QA and Retriever cache.
    Returns size, hit rates (exact vs semantic), and misses.
    """
    from backend.app.cache import get_cache_stats

    return get_cache_stats()


@router.post("/cache/clear", tags=["Admin"])
def clear_all_caches():
    """
    Clear all semantic caches. Useful after ingesting new acts.
    """
    from backend.app.cache import clear_cache

    clear_cache()
    return {"status": "success", "message": "All caches cleared"}
