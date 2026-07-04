"""
Cross-Encoder Reranker Agent for Legislative Intelligence Platform.

Uses BGE-Reranker-v2-m3 to cross-encode (query, chunk_text) pairs
and rerank the top-20 RRF results down to the top-6 most relevant.

Runs entirely on CPU to reserve GPU VRAM for the LLM.

Usage:
    from backend.app.retrieval.reranker import get_reranker_agent
    reranker = get_reranker_agent()
    top6 = reranker.rerank("loan to director", rrf_results, top_n=6)
"""

import logging
import time
from typing import Optional

from backend.app.config import get_settings, get_pipeline_config

logger = logging.getLogger(__name__)
settings = get_settings()


# ── BGE-Reranker Singleton ──────────────────────────────────
_reranker_model = None


def _get_reranker():
    """Load BGE-Reranker-v2-m3 on CPU (lazy singleton)."""
    global _reranker_model
    if _reranker_model is None:
        logger.info("Loading BGE-Reranker-v2-m3 on CPU...")
        start = time.time()
        from FlagEmbedding import FlagReranker
        _reranker_model = FlagReranker(
            settings.RERANKER_MODEL,
            use_fp16=False,  # CPU — no fp16
        )
        logger.info(f"BGE-Reranker loaded in {time.time() - start:.1f}s")
    return _reranker_model


class RerankerAgent:
    """
    Cross-encoder reranker using BGE-Reranker-v2-m3.

    Takes the merged RRF results (top-20) and reranks them using
    the cross-encoder to produce the final top-N (default 6) chunks
    for the LLM context window.
    """

    def rerank(
        self,
        query: str,
        chunks: list[dict],
        top_n: int = 6,
    ) -> list[dict]:
        """
        Rerank chunks using cross-encoder scoring.

        Args:
            query: The original user query.
            chunks: List of chunk dicts from RRF merge (each must have 'text' key).
            top_n: Number of top results to return after reranking.

        Returns:
            List of the top-N chunk dicts, sorted by reranker score descending.
            Each dict gets an added 'reranker_score' key.
        """
        if not chunks:
            return []

        if not query.strip():
            return chunks[:top_n]

        # Check config toggle
        pipeline_cfg = get_pipeline_config()
        reranking_cfg = pipeline_cfg.get("reranking", {})

        if not reranking_cfg.get("enable_reranker", True):
            logger.info("Reranker disabled via config.yaml — returning RRF top-N")
            # Passthrough: just trim to top_n without reranking
            return chunks[:top_n]

        # Read top_n from config if available
        config_top_n = reranking_cfg.get("rerank_top_n", top_n)
        top_n = min(top_n, config_top_n) if config_top_n else top_n

        try:
            reranker = _get_reranker()

            # Build (query, chunk_text) pairs for cross-encoding
            pairs = []
            valid_indices = []
            for i, chunk in enumerate(chunks):
                text = chunk.get("text", "").strip()
                if text:
                    pairs.append([query, text])
                    valid_indices.append(i)

            if not pairs:
                logger.warning("No valid text in chunks for reranking")
                return chunks[:top_n]

            # Cross-encode all pairs
            start = time.time()
            scores = reranker.compute_score(pairs, normalize=True)
            elapsed = time.time() - start

            # Handle single score (returned as float, not list)
            if isinstance(scores, (int, float)):
                scores = [scores]

            logger.info(
                f"Reranker scored {len(pairs)} pairs in {elapsed:.2f}s"
            )

            # Attach scores to chunks and sort
            scored_chunks = []
            for idx, score in zip(valid_indices, scores):
                chunk = chunks[idx].copy()
                chunk["reranker_score"] = float(score)
                scored_chunks.append(chunk)

            # Sort by reranker score descending
            scored_chunks.sort(key=lambda x: x["reranker_score"], reverse=True)

            # Return top-N
            result = scored_chunks[:top_n]

            if result:
                logger.info(
                    f"Reranked {len(chunks)} → {len(result)} chunks "
                    f"(top score: {result[0]['reranker_score']:.4f}, "
                    f"bottom score: {result[-1]['reranker_score']:.4f})"
                )

            return result

        except Exception as e:
            logger.error(f"Reranker failed: {e}. Falling back to RRF top-N.")
            return chunks[:top_n]


# Module-level singleton
_reranker_agent: Optional[RerankerAgent] = None


def get_reranker_agent() -> RerankerAgent:
    """Get or create the singleton reranker agent."""
    global _reranker_agent
    if _reranker_agent is None:
        _reranker_agent = RerankerAgent()
    return _reranker_agent
