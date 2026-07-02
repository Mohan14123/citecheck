"""
PostgreSQL Full-Text Search Agent for Legislative Intelligence Platform.

Uses PostgreSQL's tsvector/tsquery for keyword-based search against
the sections table. Complements FAISS semantic search by catching
exact legal terminology and section references.

Usage:
    from backend.app.retrieval.postgres_search import PostgresSearchAgent
    agent = PostgresSearchAgent()
    results = agent.search("loan director", top_k=20, db=session)
"""

import logging
from typing import Optional

from sqlalchemy import text as sa_text, func
from sqlalchemy.orm import Session

from backend.app.models.db_models import Section

logger = logging.getLogger(__name__)


class PostgresSearchAgent:
    """
    PostgreSQL tsvector-based keyword search over legislative sections.

    Uses ts_rank for relevance scoring and plainto_tsquery for
    natural language query parsing.
    """

    def search(
        self,
        query: str,
        db: Session,
        top_k: int = 20,
        act_id_filter: Optional[str] = None,
    ) -> list[dict]:
        """
        Search sections using PostgreSQL full-text search.

        Args:
            query: Natural language search query.
            db: SQLAlchemy database session.
            top_k: Number of results to return.
            act_id_filter: Optional filter to restrict results to a specific act.

        Returns:
            List of dicts with keys: chunk_id, section_id, act_id,
            section_number, section_title, chapter, text, score, source.
        """
        if not query.strip():
            return []

        # Build the tsquery from natural language
        # plainto_tsquery handles spaces as AND automatically
        try:
            # First try plainto_tsquery for natural language
            sql = """
                SELECT
                    s.id,
                    s.act_id,
                    s.number,
                    s.title,
                    s.chapter,
                    s.full_text,
                    ts_rank(s.search_vector, plainto_tsquery('english', :query)) AS rank
                FROM sections s
                WHERE s.search_vector @@ plainto_tsquery('english', :query)
            """

            params = {"query": query, "top_k": top_k}

            if act_id_filter:
                sql += " AND s.act_id = :act_id"
                params["act_id"] = act_id_filter

            sql += " ORDER BY rank DESC LIMIT :top_k"

            rows = db.execute(sa_text(sql), params).fetchall()

            # If plainto_tsquery returns no results, try a more permissive approach
            if not rows:
                # Split query into individual words and OR them
                words = query.strip().split()
                if len(words) > 1:
                    or_query = " | ".join(words)
                    sql_or = """
                        SELECT
                            s.id,
                            s.act_id,
                            s.number,
                            s.title,
                            s.chapter,
                            s.full_text,
                            ts_rank(s.search_vector, to_tsquery('english', :query)) AS rank
                        FROM sections s
                        WHERE s.search_vector @@ to_tsquery('english', :query)
                    """
                    params_or = {"query": or_query, "top_k": top_k}

                    if act_id_filter:
                        sql_or += " AND s.act_id = :act_id"
                        params_or["act_id"] = act_id_filter

                    sql_or += " ORDER BY rank DESC LIMIT :top_k"
                    rows = db.execute(sa_text(sql_or), params_or).fetchall()

        except Exception as e:
            logger.error(f"PostgreSQL search failed: {e}")
            return []

        results = []
        for row in rows:
            # Truncate text for preview
            text = row.full_text
            if len(text) > 500:
                text = text[:500] + "..."

            results.append({
                "chunk_id": f"{row.id}_pg",  # Distinguish from FAISS chunk IDs
                "section_id": row.id,
                "act_id": row.act_id,
                "section_number": row.number,
                "section_title": row.title,
                "chapter": row.chapter or "",
                "text": text,
                "score": float(row.rank) if row.rank else 0.0,
                "source": "postgres",
            })

        return results


# Module-level singleton
_pg_agent: Optional[PostgresSearchAgent] = None


def get_postgres_agent() -> PostgresSearchAgent:
    """Get or create the singleton PostgreSQL search agent."""
    global _pg_agent
    if _pg_agent is None:
        _pg_agent = PostgresSearchAgent()
    return _pg_agent
