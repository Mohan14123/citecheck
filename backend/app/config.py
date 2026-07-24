"""
Application settings loaded from .env file + config.yaml pipeline toggles.

Uses pydantic-settings BaseSettings for typed, validated configuration.
Singleton pattern via @lru_cache ensures settings are loaded once.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings


# ── Project root (two levels up from backend/app/config.py) ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application configuration loaded from environment variables / .env file."""

    # --- Database (PostgreSQL) ---
    DATABASE_URL: str = "postgresql://legai:legai_password@localhost:5432/legai_db"

    # --- Qdrant ---
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "legal_chunks"

    # --- Neo4j ---
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "legai_password"

    # --- Local LLM (Ollama — optional fallback) ---
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    MAIN_MODEL: str = "qwen2.5:3b"

    # --- LLM Provider (BYOK Multi-Provider) ---
    DEFAULT_LLM_PROVIDER: str = "groq"

    # --- Embedding & Reranking Models (CPU) ---
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"

    # --- Data Paths ---
    DATA_DIR: str = "data"

    # --- Pipeline Config ---
    CONFIG_PATH: str = "config.yaml"

    model_config = {
        "env_file": str(PROJECT_ROOT / ".env"),
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }


def _load_pipeline_config(config_path: str) -> dict[str, Any]:
    """Load pipeline toggle configuration from config.yaml."""
    path = PROJECT_ROOT / config_path
    if path.exists():
        with open(path, "r") as f:
            return yaml.safe_load(f) or {}
    return {}


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings (singleton)."""
    return Settings()


@lru_cache()
def get_pipeline_config() -> dict[str, Any]:
    """Get cached pipeline configuration from config.yaml (singleton)."""
    settings = get_settings()
    return _load_pipeline_config(settings.CONFIG_PATH)
