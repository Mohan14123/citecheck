"""
FastAPI application entry point for the Legislative Intelligence Platform.

Provides:
  - CORS middleware for frontend access
  - Lifespan handler to verify DB connection on startup
  - GET /health endpoint with component status checks
  - Router includes for search, qa, amendments, compliance, admin
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import engine, get_db, Base
from backend.app.models.schemas import HealthResponse

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    On startup: verify database connection and log component status.
    On shutdown: dispose engine connections.
    """
    # --- Startup ---
    logger.info("Starting Legislative Intelligence Platform API...")

    # Verify PostgreSQL connection
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            result.close()
        logger.info("✓ PostgreSQL connection verified")
    except Exception as e:
        logger.error(f"✗ PostgreSQL connection failed: {e}")

    # Check FAISS index
    faiss_path = Path(settings.FAISS_INDEX_PATH)
    if faiss_path.exists():
        size_mb = faiss_path.stat().st_size / (1024 * 1024)
        logger.info(f"✓ FAISS index found ({size_mb:.1f} MB)")
    else:
        logger.warning(f"✗ FAISS index not found at {faiss_path}")

    # Check graph
    graph_path = Path(settings.GRAPH_PATH)
    if graph_path.exists():
        size_kb = graph_path.stat().st_size / 1024
        logger.info(f"✓ Legal graph found ({size_kb:.0f} KB)")
    else:
        logger.warning(f"✗ Legal graph not found at {graph_path}")

    yield

    # --- Shutdown ---
    logger.info("Shutting down API...")
    engine.dispose()
    logger.info("Database connections disposed.")


# --- FastAPI App ---

app = FastAPI(
    title="Legislative Intelligence Platform",
    description=(
        "Intelligence layer over Indian legislation. "
        "Hybrid retrieval (FAISS + PostgreSQL + NetworkX) with "
        "multi-LLM verification pipeline."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Health Check ---

@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(db: Session = Depends(get_db)):
    """
    System health check.

    Verifies connectivity to PostgreSQL, existence of FAISS index,
    and existence of NetworkX graph file.
    """
    # Check PostgreSQL
    db_status = "unhealthy"
    try:
        db.execute(text("SELECT 1"))
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {e}"

    # Check FAISS index
    faiss_path = Path(settings.FAISS_INDEX_PATH)
    faiss_status = "healthy" if faiss_path.exists() else "not_found"

    # Check graph
    graph_path = Path(settings.GRAPH_PATH)
    graph_status = "healthy" if graph_path.exists() else "not_found"

    # Overall status
    if db_status == "healthy" and faiss_status == "healthy" and graph_status == "healthy":
        overall = "healthy"
    elif db_status == "healthy":
        overall = "degraded"
    else:
        overall = "unhealthy"

    return HealthResponse(
        status=overall,
        database=db_status,
        faiss_index=faiss_status,
        graph=graph_status,
        timestamp=datetime.utcnow(),
    )


# --- Routers (stubs for now, will be filled in Week 3+) ---
# from backend.app.routers import search, qa, amendments, compliance, admin
# app.include_router(search.router, prefix="/v1", tags=["Search"])
# app.include_router(qa.router, prefix="/v1", tags=["Q&A"])
# app.include_router(amendments.router, prefix="/v1", tags=["Amendments"])
# app.include_router(compliance.router, prefix="/v1", tags=["Compliance"])
# app.include_router(admin.router, prefix="/v1/admin", tags=["Admin"])


@app.get("/", tags=["System"])
def root():
    """API root — redirect to docs."""
    return {
        "name": "Legislative Intelligence Platform",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
    }
