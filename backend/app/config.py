"""
Application settings loaded from .env file.

Uses pydantic-settings BaseSettings for typed, validated configuration.
Singleton pattern via @lru_cache ensures settings are loaded once.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration loaded from environment variables / .env file."""

    # --- Database ---
    DATABASE_URL: str = "postgresql://legai:legai_password@localhost:5432/legai_db"

    # --- Local LLM Models (Ollama) ---
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    MAIN_MODEL: str = "qwen3:8b-q4_k_m"
    CHECK_MODEL: str = "qwen3:1.7b-q4_k_m"
    AUTH_MODEL: str = "qwen3:1.7b-q4_k_m"

    # --- Embedding Model ---
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # --- Data Paths ---
    DATA_DIR: str = "data"
    FAISS_INDEX_PATH: str = "data/faiss_index.bin"
    CHUNK_METADATA_DB: str = "data/chunk_metadata.db"
    GRAPH_PATH: str = "data/legal_graph.graphml"

    model_config = {
        "env_file": str(Path(__file__).resolve().parent.parent.parent / ".env"),
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings (singleton)."""
    return Settings()
