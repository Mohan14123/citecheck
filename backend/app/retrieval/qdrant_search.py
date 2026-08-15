"""
Qdrant Semantic Search Agent for Legislative Intelligence Platform.

Uses BGE-M3 (1024-dim dense vectors) for query embedding and Qdrant
for cosine similarity search. Supports metadata filtering (CHG-004)
on act_id, year, chapter, and jurisdiction.

All embedding computation runs on GPU for maximum performance.

Usage:
    from backend.app.retrieval.qdrant_search import get_qdrant_agent
    agent = get_qdrant_agent()
    results = agent.search("loan to director", top_k=20, filters={"act_id": "companies_act_2013"})
"""

import logging
import time
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.app.config import get_settings, get_pipeline_config

logger = logging.getLogger(__name__)
settings = get_settings()


# ── BGE-M3 Embedding Singleton ──────────────────────────────
_embedder = None


def _get_embedder():
    """Load BGE-M3 embedding model on CPU (lazy singleton)."""
    global _embedder
    if _embedder is None:
        logger.info("Loading BGE-M3 embedding model on GPU...")
        start = time.time()
        from FlagEmbedding import BGEM3FlagModel

        _embedder = BGEM3FlagModel(
            settings.EMBEDDING_MODEL,
            use_fp16=True,  # GPU — use fp16
            device="cuda",
        )
        logger.info(f"BGE-M3 loaded in {time.time() - start:.1f}s")
    return _embedder


def _embed_query(query: str) -> list[float]:
    """
    Embed a single query using BGE-M3 (dense vector only).

    Returns:
        1024-dim float vector.
    """
    model = _get_embedder()
    output = model.encode(
        [query],
        batch_size=1,
        max_length=512,
    )
    return output["dense_vecs"][0].tolist()


class QdrantSearchAgent:
    """
    Qdrant-based semantic search over legislative chunks.

    Uses BGE-M3 to embed queries and searches the Qdrant `legal_chunks`
    collection with cosine similarity. Supports metadata pre-filtering
    (CHG-004) to narrow the search space.
    """

    def __init__(self):
        """Initialize Qdrant client connection."""
        self._client = QdrantClient(url=settings.QDRANT_URL, timeout=30)
        self._collection = settings.QDRANT_COLLECTION
        logger.info(
            f"QdrantSearchAgent initialized: {settings.QDRANT_URL}/{self._collection}"
        )

    def _build_filter(self, filters: Optional[dict] = None) -> Optional[Filter]:
        """
        Build a Qdrant Filter from metadata parameters (CHG-004).

        Supported filter keys:
            - act_id: exact match on act identifier
            - year: exact match on enactment year
            - chapter: exact match on chapter label
            - jurisdiction: exact match on jurisdiction

        Args:
            filters: Dict of filter parameters.

        Returns:
            Qdrant Filter object, or None if no filters provided.
        """
        if not filters:
            return None

        conditions: list[
            FieldCondition
            | IsEmptyCondition
            | IsNullCondition
            | HasIdCondition
            | HasVectorCondition
            | NestedCondition
            | Filter
        ] = []

        if "act_id" in filters and filters["act_id"]:
            conditions.append(
                FieldCondition(
                    key="act_id",
                    match=MatchValue(value=filters["act_id"]),
                )
            )

        if "year" in filters and filters["year"]:
            conditions.append(
                FieldCondition(
                    key="year",
                    match=MatchValue(value=int(filters["year"])),
                )
            )

        if "chapter" in filters and filters["chapter"]:
            conditions.append(
                FieldCondition(
                    key="chapter",
                    match=MatchValue(value=filters["chapter"]),
                )
            )

        if "jurisdiction" in filters and filters["jurisdiction"]:
            conditions.append(
                FieldCondition(
                    key="jurisdiction",
                    match=MatchValue(value=filters["jurisdiction"]),
                )
            )

        if not conditions:
            return None

        return Filter(must=conditions)

    def search(
        self,
        query: str,
        top_k: int = 20,
        filters: Optional[dict] = None,
    ) -> list[dict]:
        """
        Semantic search via BGE-M3 query embedding → Qdrant cosine search.

        Args:
            query: Natural language search query.
            top_k: Number of results to return.
            filters: Optional metadata filters (act_id, year, chapter, jurisdiction).

        Returns:
            List of dicts with keys: chunk_id, section_id, act_id,
            section_number, section_title, chapter, text, score, source.
        """
        if not query.strip():
            return []

        # Check config toggle
        pipeline_cfg = get_pipeline_config()
        retrieval_cfg = pipeline_cfg.get("retrieval", {})
        if not retrieval_cfg.get("enable_qdrant", True):
            logger.info("Qdrant search disabled via config.yaml")
            return []

        try:
            # Embed the query
            start = time.time()
            query_vector = _embed_query(query)
            embed_time = time.time() - start

            # Build metadata filter
            qdrant_filter = self._build_filter(filters)

            # Search Qdrant
            search_start = time.time()
            response = self._client.query_points(
                collection_name=self._collection,
                query=query_vector,
                query_filter=qdrant_filter,
                limit=top_k,
                with_payload=True,
            )
            hits = response.points
            search_time = time.time() - search_start

            logger.info(
                f"Qdrant search: {len(hits)} hits in "
                f"{embed_time:.2f}s (embed) + {search_time:.2f}s (search)"
            )

        except Exception as e:
            logger.error(f"Qdrant search failed: {e}")
            return []

        # Convert hits to result dicts
        results = []
        for hit in hits:
            payload = hit.payload or {}

            text = payload.get("text", "")

            results.append(
                {
                    "chunk_id": payload.get("chunk_id", str(hit.id)),
                    "section_id": payload.get("section_id", ""),
                    "act_id": payload.get("act_id", ""),
                    "section_number": payload.get("section_number", ""),
                    "section_title": payload.get("section_title", ""),
                    "chapter": payload.get("chapter", ""),
                    "text": text,
                    "score": float(hit.score),
                    "source": "qdrant",
                }
            )

        return results


# Module-level singleton
_qdrant_agent: Optional[QdrantSearchAgent] = None


def get_qdrant_agent() -> QdrantSearchAgent:
    """Get or create the singleton Qdrant search agent."""
    global _qdrant_agent
    if _qdrant_agent is None:
        _qdrant_agent = QdrantSearchAgent()
    return _qdrant_agent
