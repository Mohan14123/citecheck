import hashlib
import json
from typing import Any, Dict, Optional

from cachetools import TTLCache

# Cache up to 1000 items, with a Time-To-Live of 1 hour (3600 seconds)
qa_response_cache = TTLCache(maxsize=1000, ttl=3600)

def generate_cache_key(query: str, filters: Optional[Dict[str, Any]] = None) -> str:
    """Generate a deterministic hash key for a given query and filters."""
    # Create a deterministic dictionary combining query and filters
    data = {
        "query": query.strip().lower(),
        "filters": filters or {}
    }
    # Convert to a stable JSON string
    json_str = json.dumps(data, sort_keys=True)
    # Return MD5 hash
    return hashlib.md5(json_str.encode("utf-8")).hexdigest()

def get_cached_response(query: str, filters: Optional[Dict[str, Any]] = None) -> Optional[Any]:
    """Retrieve a cached response if it exists."""
    key = generate_cache_key(query, filters)
    return qa_response_cache.get(key)

def set_cached_response(query: str, response: Any, filters: Optional[Dict[str, Any]] = None) -> None:
    """Store a response in the cache."""
    key = generate_cache_key(query, filters)
    qa_response_cache[key] = response
