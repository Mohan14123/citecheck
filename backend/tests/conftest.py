"""
Shared pytest fixtures for the Legislative Intelligence Platform test suite.

Provides mock configurations, sample data, and utility fixtures that
avoid external dependencies (Qdrant, Neo4j, PostgreSQL, Ollama).
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure the project root is on sys.path for imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ── Test Config ──────────────────────────────────────────────

TEST_PIPELINE_CONFIG = {
    "retrieval": {
        "enable_qdrant": True,
        "enable_postgres_fts": True,
        "enable_neo4j": True,
        "enable_graph_expansion": True,
        "parallel_retrieval": False,  # Sequential for test determinism
    },
    "reranking": {
        "enable_reranker": False,  # Skip real cross-encoder in tests
        "reranker_model": "BAAI/bge-reranker-v2-m3",
        "rrf_k": 60,
        "rrf_top_n": 20,
        "rerank_top_n": 6,
    },
    "query": {
        "enable_intent_classification": False,  # Use heuristic in tests
        "enable_query_rewriting": False,
        "enable_metadata_filtering": True,
    },
    "generation": {
        "llm_model": "test-model",
        "num_ctx": 8192,
        "thinking": False,
        "temperature": 0.3,
        "enable_prompt_routing": True,
    },
    "citation": {
        "enable_citation_verification": True,
        "enable_text_verification": True,
        "max_retries": 1,
    },
    "output": {
        "enable_confidence_score": True,
        "enable_context_optimization": False,
    },
    "caching": {
        "enable_embedding_cache": False,
        "enable_retrieval_cache": False,
        "enable_response_cache": False,
    },
}


@pytest.fixture(autouse=True)
def mock_pipeline_config(monkeypatch):
    """
    Override get_pipeline_config for all tests.

    Returns a deterministic config dict that mirrors config.yaml
    but with safe defaults for testing (no real services).
    """
    from backend.app import config

    # Clear the lru_cache so subsequent calls hit our patched function
    config.get_pipeline_config.cache_clear()

    # Patch the underlying loader so ALL imported references to get_pipeline_config use this
    monkeypatch.setattr(config, "_load_pipeline_config", lambda path: TEST_PIPELINE_CONFIG)

    yield TEST_PIPELINE_CONFIG

    # Clear cache again on teardown
    config.get_pipeline_config.cache_clear()


# ── Sample Data Fixtures ─────────────────────────────────────

@pytest.fixture
def sample_context_chunks():
    """Six sample context chunks simulating reranked results."""
    return [
        {
            "chunk_id": "companies_act_2013_s185_chunk_0",
            "section_id": "companies_act_2013_s185",
            "act_id": "companies_act_2013",
            "section_number": "185",
            "section_title": "Loan to directors, etc.",
            "chapter": "XII",
            "text": (
                "No company shall directly or indirectly advance any loan, "
                "including any loan represented by a book debt, to any of its "
                "directors or to any other person in whom the director is interested "
                "or give any guarantee or provide any security in connection with "
                "any loan taken by him or such other person."
            ),
            "score": 0.92,
            "reranker_score": 0.95,
            "source": "qdrant",
        },
        {
            "chunk_id": "companies_act_2013_s186_chunk_0",
            "section_id": "companies_act_2013_s186",
            "act_id": "companies_act_2013",
            "section_number": "186",
            "section_title": "Loan and investment by company",
            "chapter": "XII",
            "text": (
                "No company shall directly or indirectly make any loan to any "
                "person or other body corporate or give any guarantee or provide "
                "security in connection with a loan to any other body corporate "
                "or person exceeding sixty per cent of its paid-up share capital."
            ),
            "score": 0.88,
            "reranker_score": 0.89,
            "source": "qdrant",
        },
        {
            "chunk_id": "companies_act_2013_s187_chunk_0",
            "section_id": "companies_act_2013_s187",
            "act_id": "companies_act_2013",
            "section_number": "187",
            "section_title": "Investments of company to be held in its own name",
            "chapter": "XII",
            "text": (
                "All investments made by a company in any property or securities "
                "shall be held by the company in its own name."
            ),
            "score": 0.75,
            "reranker_score": 0.78,
            "source": "postgres",
        },
        {
            "chunk_id": "it_act_2000_s43_chunk_0",
            "section_id": "it_act_2000_s43",
            "act_id": "it_act_2000",
            "section_number": "43",
            "section_title": "Penalty and compensation for damage to computer",
            "chapter": "IX",
            "text": (
                "If any person without permission of the owner accesses or "
                "secures access to such computer, computer system or computer "
                "network, he shall be liable to pay damages by way of compensation "
                "to the person so affected."
            ),
            "score": 0.65,
            "reranker_score": 0.70,
            "source": "postgres",
        },
        {
            "chunk_id": "it_act_2000_s66_chunk_0",
            "section_id": "it_act_2000_s66",
            "act_id": "it_act_2000",
            "section_number": "66",
            "section_title": "Computer related offences",
            "chapter": "XI",
            "text": (
                "If any person, dishonestly or fraudulently, does any act referred "
                "to in section 43, he shall be punishable with imprisonment for a "
                "term which may extend to three years or with fine which may extend "
                "to five lakh rupees or with both."
            ),
            "score": 0.60,
            "reranker_score": 0.65,
            "source": "neo4j",
        },
        {
            "chunk_id": "consumer_protection_act_2019_s2_chunk_0",
            "section_id": "consumer_protection_act_2019_s2",
            "act_id": "consumer_protection_act_2019",
            "section_number": "2",
            "section_title": "Definitions",
            "chapter": "I",
            "text": (
                "In this Act, unless the context otherwise requires, 'consumer' "
                "means any person who buys any goods for a consideration."
            ),
            "score": 0.55,
            "reranker_score": 0.58,
            "source": "neo4j",
        },
    ]


@pytest.fixture
def sample_valid_citations():
    """Citations that all reference valid chunk_ids from sample_context_chunks."""
    return [
        {
            "chunk_id": "companies_act_2013_s185_chunk_0",
            "quote": "No company shall directly or indirectly advance any loan",
        },
        {
            "chunk_id": "companies_act_2013_s186_chunk_0",
            "quote": "No company shall directly or indirectly make any loan",
        },
    ]


@pytest.fixture
def sample_invalid_citations():
    """Citations that reference non-existent chunk_ids."""
    return [
        {
            "chunk_id": "companies_act_2013_s185_chunk_0",
            "quote": "No company shall directly or indirectly advance any loan",
        },
        {
            "chunk_id": "FABRICATED_CHUNK_ID_999",
            "quote": "This text does not exist anywhere",
        },
        {
            "chunk_id": "HALLUCINATED_SECTION_42",
            "quote": "Made up legal text",
        },
    ]


@pytest.fixture
def sample_pipeline_state(sample_context_chunks, sample_valid_citations):
    """A complete PipelineState dict after a successful pipeline run."""
    return {
        "query": "What is the penalty for loans to directors?",
        "filters": {},
        "intent": "qa",
        "rewritten_query": "penalty loan director companies act section 185",
        "qdrant_results": sample_context_chunks[:2],
        "postgres_results": sample_context_chunks[2:4],
        "neo4j_results": sample_context_chunks[4:6],
        "rrf_results": sample_context_chunks,
        "reranked_results": sample_context_chunks,
        "context_chunks": sample_context_chunks,
        "llm_response": {
            "answer": "Section 185 prohibits loans to directors.",
            "citations": sample_valid_citations,
        },
        "answer": "Section 185 prohibits loans to directors.",
        "citations": sample_valid_citations,
        "retry_count": 1,
        "verified": True,
        "invalid_citations": [],
        "invalid_quotes": [],
        "confidence_score": 0.0,
        "processing_metadata": {"start_time": 1000000.0},
    }
