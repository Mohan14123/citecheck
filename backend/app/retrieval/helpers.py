import logging
from typing import Optional

from sqlalchemy.orm import Session
from backend.app.database import SessionLocal

logger = logging.getLogger(__name__)

def run_qdrant_search(query: str, top_k: int, filters: Optional[dict]) -> list[dict]:
    """Execute Qdrant semantic search."""
    try:
        from backend.app.retrieval.qdrant_search import get_qdrant_agent

        agent = get_qdrant_agent()
        results = agent.search(query=query, top_k=top_k, filters=filters)
        logger.info(f"  Qdrant: {len(results)} results")
        return results
    except Exception as e:
        logger.error(f"  Qdrant search failed: {e}")
        return []


def run_postgres_search(
    query: str,
    top_k: int,
    db: Optional[Session] = None,
    act_id_filter: Optional[str] = None,
    year_filter: Optional[int] = None,
    chapter_filter: Optional[str] = None,
) -> list[dict]:
    """Execute PostgreSQL keyword search (thread-safe)."""
    try:
        from backend.app.retrieval.postgres_search import get_postgres_agent

        agent = get_postgres_agent()
        
        # Use provided db session or create a new dedicated session for this thread
        own_db = False
        if db is None:
            db = SessionLocal()
            own_db = True
            
        try:
            results = agent.search(
                query=query,
                db=db,
                top_k=top_k,
                act_id_filter=act_id_filter,
                year_filter=year_filter,
                chapter_filter=chapter_filter,
            )
            logger.info(f"  PostgreSQL: {len(results)} results")
            return results
        finally:
            if own_db:
                db.close()
    except Exception as e:
        logger.error(f"  PostgreSQL search failed: {e}")
        return []


def run_neo4j_search(
    seed_ids: list[str], max_hops: int, max_results: int
) -> list[dict]:
    """Execute Neo4j structural search."""
    try:
        from backend.app.retrieval.neo4j_search import get_neo4j_agent

        agent = get_neo4j_agent()
        results = agent.search(
            seed_section_ids=seed_ids,
            max_hops=max_hops,
            max_results=max_results,
        )
        logger.info(f"  Neo4j: {len(results)} results from {len(seed_ids)} seeds")
        return results
    except Exception as e:
        logger.error(f"  Neo4j search failed: {e}")
        return []
