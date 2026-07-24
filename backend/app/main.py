"""
FastAPI application entry point for the Legislative Intelligence Platform.

Provides:
  - CORS middleware for frontend access
  - Lifespan handler to verify DB + Qdrant + Neo4j on startup
  - GET /health endpoint with component status checks
  - Router includes for search, qa, amendments, compliance, admin
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import get_settings, get_pipeline_config
from backend.app.database import engine, get_db

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    On startup: verify PostgreSQL, Qdrant, and Neo4j connections.
    On shutdown: dispose engine connections.
    """
    # --- Startup ---
    logger.info("Starting Legislative Intelligence Platform API...")
    pipeline_cfg = get_pipeline_config()
    logger.info(f"Pipeline config loaded: {len(pipeline_cfg)} sections")

    # Verify PostgreSQL connection
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            result.close()
        logger.info("✓ PostgreSQL connection verified")
    except Exception as e:
        logger.error(f"✗ PostgreSQL connection failed: {e}")

    # Verify Qdrant connection
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.QDRANT_URL}/healthz", timeout=5.0)
            if resp.status_code == 200:
                logger.info("✓ Qdrant connection verified")
            else:
                logger.warning(f"✗ Qdrant returned status {resp.status_code}")
    except Exception as e:
        logger.warning(f"✗ Qdrant connection failed: {e}")

    # Verify Neo4j connection
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        driver.verify_connectivity()
        driver.close()
        logger.info("✓ Neo4j connection verified")
    except Exception as e:
        logger.warning(f"✗ Neo4j connection failed: {e}")

    yield

    # --- Shutdown ---
    logger.info("Shutting down API...")
    engine.dispose()
    logger.info("Database connections disposed.")


# --- FastAPI App ---

app = FastAPI(
    title="Legislative Intelligence Platform",
    description=(
        "Enterprise RAG intelligence layer over Indian legislation. "
        "Hybrid retrieval (Qdrant + PostgreSQL + Neo4j) with "
        "LangGraph orchestration and deterministic citation verification."
    ),
    version="0.2.0",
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


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)):
    """
    System health check.

    Verifies connectivity to PostgreSQL, Qdrant, and Neo4j.
    """
    # Check PostgreSQL
    db_status = "unhealthy"
    try:
        db.execute(text("SELECT 1"))
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {e}"

    # Check Qdrant
    qdrant_status = "unhealthy"
    try:
        import httpx as _httpx

        resp = _httpx.get(f"{settings.QDRANT_URL}/healthz", timeout=5.0)
        qdrant_status = (
            "healthy" if resp.status_code == 200 else f"status_{resp.status_code}"
        )
    except Exception as e:
        qdrant_status = f"unhealthy: {e}"

    # Check Neo4j
    neo4j_status = "unhealthy"
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        driver.verify_connectivity()
        driver.close()
        neo4j_status = "healthy"
    except Exception as e:
        neo4j_status = f"unhealthy: {e}"

    # Overall status
    all_healthy = all(s == "healthy" for s in [db_status, qdrant_status, neo4j_status])
    db_healthy = db_status == "healthy"

    if all_healthy:
        overall = "healthy"
    elif db_healthy:
        overall = "degraded"
    else:
        overall = "unhealthy"

    return {
        "status": overall,
        "database": db_status,
        "qdrant": qdrant_status,
        "neo4j": neo4j_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# --- Routers ---
from backend.app.routers import search, qa, analyze  # noqa: E402
from pydantic import BaseModel
from backend.app.llm.llm_client import UnifiedLLMClient, get_llm_client

app.include_router(search.router, prefix="/v1", tags=["Search"])
app.include_router(qa.router, prefix="/v1", tags=["Q&A"])
app.include_router(analyze.router, prefix="/v1", tags=["Analyze"])

from backend.app.routers import amendments, compliance, admin
app.include_router(amendments.router, prefix="/v1/amendments", tags=["Amendments"])
app.include_router(compliance.router, prefix="/v1/compliance", tags=["Compliance"])
app.include_router(admin.router, prefix="/v1/admin", tags=["Admin"])


class TestLLMRequest(BaseModel):
    provider: str
    api_key: str
    model: str | None = None

@app.post("/v1/test-llm", tags=["System"])
async def test_llm_connection(request: TestLLMRequest):
    """
    Test the LLM connection with the provided API key and provider.
    """
    try:
        client = get_llm_client()
        messages = [{"role": "user", "content": "Reply with only the word 'OK'."}]
        
        response = await client.chat_completion(
            messages=messages,
            provider=request.provider,
            api_key=request.api_key,
            model=request.model,
            temperature=0.0,
            max_tokens=10
        )
        
        if "OK" in response.get("content", "").upper() or response.get("content"):
            return {"status": "success", "message": "Connection successful"}
        else:
            return {"status": "error", "message": "Empty response from provider"}
            
    except Exception as e:
        logger.error(f"Test LLM connection failed: {e}")
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/", tags=["System"])
def root():
    """API root — service info."""
    return {
        "name": "Legislative Intelligence Platform",
        "version": "0.3.0",
        "architecture": "Enterprise RAG (Qdrant + Neo4j + LangGraph)",
        "docs": "/docs",
        "health": "/health",
    }
