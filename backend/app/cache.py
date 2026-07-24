"""
Semantic Response Cache for the Legislative Intelligence Platform.

Implements an exact match and semantic similarity cache for LLM responses
and retrieval results. Uses BGE-M3 embeddings to find semantically
similar queries (similarity > 0.95) to reuse previous expensive LLM calls.
"""

import hashlib
import json
import logging
import math
from typing import Any, Dict, Optional, Tuple

from cachetools import TTLCache

logger = logging.getLogger(__name__)

# Main cache: stores up to 1000 items with a 1-hour TTL
# Key: string (hash), Value: Tuple[query_embedding, response_data, filters]
_cache = TTLCache(maxsize=1000, ttl=3600)

# Track stats for admin UI
_stats = {
    "hits_exact": 0,
    "hits_semantic": 0,
    "misses": 0,
    "sets": 0,
}


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Compute cosine similarity between two dense vectors."""
    if not vec1 or not vec2 or len(vec1) != len(vec2):
        return 0.0
    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    norm_a = math.sqrt(sum(a * a for a in vec1))
    norm_b = math.sqrt(sum(b * b for b in vec2))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot_product / (norm_a * norm_b)


def generate_cache_key(query: str, filters: Optional[Dict[str, Any]] = None) -> str:
    """Generate a deterministic hash key for an exact query match."""
    data = {
        "query": query.strip().lower(),
        "filters": filters or {}
    }
    json_str = json.dumps(data, sort_keys=True)
    return hashlib.md5(json_str.encode("utf-8")).hexdigest()


def get_cached_response(
    query: str, 
    filters: Optional[Dict[str, Any]] = None,
    threshold: float = 0.95
) -> Optional[Any]:
    """
    Retrieve a cached response using exact match, falling back to
    semantic similarity if an embedding match > threshold is found.
    """
    # 1. Exact Match
    exact_key = generate_cache_key(query, filters)
    if exact_key in _cache:
        logger.info(f"Cache hit (exact) for query: '{query[:30]}...'")
        _stats["hits_exact"] += 1
        return _cache[exact_key][1]

    # 2. Semantic Match (Only if threshold < 1.0)
    if threshold < 1.0 and len(_cache) > 0:
        try:
            # We import embedder lazily to avoid circular imports / loading at startup
            from backend.app.retrieval.qdrant_search import _embed_query
            query_embedding = _embed_query(query)
            
            best_score = 0.0
            best_response = None
            
            # Linear scan of cache (acceptable for max 1000 items)
            for key, (cached_emb, cached_resp, cached_filters) in _cache.items():
                # Filters must match exactly for semantic hits to be valid
                if filters != cached_filters:
                    continue
                    
                if not cached_emb:
                    continue
                    
                score = _cosine_similarity(query_embedding, cached_emb)
                if score > best_score:
                    best_score = score
                    best_response = cached_resp
                    
            if best_score >= threshold and best_response:
                logger.info(
                    f"Cache hit (semantic) for query: '{query[:30]}...' "
                    f"with score {best_score:.3f}"
                )
                _stats["hits_semantic"] += 1
                return best_response
                
        except Exception as e:
            logger.error(f"Semantic cache check failed: {e}")

    _stats["misses"] += 1
    return None


def set_cached_response(
    query: str, 
    response: Any, 
    filters: Optional[Dict[str, Any]] = None
) -> None:
    """Store a response in the cache with its query embedding."""
    try:
        from backend.app.retrieval.qdrant_search import _embed_query
        query_embedding = _embed_query(query)
    except Exception as e:
        logger.warning(f"Failed to embed query for cache: {e}")
        query_embedding = []
        
    exact_key = generate_cache_key(query, filters)
    _cache[exact_key] = (query_embedding, response, filters or {})
    _stats["sets"] += 1


def get_cache_stats() -> dict[str, Any]:
    """Return cache statistics for the admin UI."""
    total_hits = _stats["hits_exact"] + _stats["hits_semantic"]
    total_requests = total_hits + _stats["misses"]
    hit_rate = (total_hits / total_requests) if total_requests > 0 else 0.0
    
    return {
        "size": len(_cache),
        "max_size": _cache.maxsize,
        "hits_exact": _stats["hits_exact"],
        "hits_semantic": _stats["hits_semantic"],
        "misses": _stats["misses"],
        "sets": _stats["sets"],
        "hit_rate": round(hit_rate, 3),
        "ttl_seconds": 3600
    }

def clear_cache() -> None:
    """Clear all items from the cache."""
    _cache.clear()
    logger.info("Cache cleared via admin command.")
