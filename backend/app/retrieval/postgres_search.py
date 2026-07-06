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

from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session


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
        year_filter: Optional[int] = None,
        chapter_filter: Optional[str] = None,
    ) -> list[dict]:
        """
        Search sections using PostgreSQL full-text search.

        Supports metadata filtering (CHG-004) to narrow the search space
        before keyword matching.

        Args:
            query: Natural language search query.
            db: SQLAlchemy database session.
            top_k: Number of results to return.
            act_id_filter: Optional filter to restrict results to a specific act.
            year_filter: Optional filter by Act enactment year.
            chapter_filter: Optional filter by chapter label.

        Returns:
            List of dicts with keys: chunk_id, section_id, act_id,
            section_number, section_title, chapter, text, score, source.
        """
        if not query.strip():
            return []

        # Build the tsquery from natural language
        # plainto_tsquery handles spaces as AND automatically
        try:
            # Determine if we need a JOIN to the acts table (for year filter)
            needs_act_join = year_filter is not None

            if needs_act_join:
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
                    JOIN acts a ON s.act_id = a.id
                    WHERE s.search_vector @@ plainto_tsquery('english', :query)
                """
            else:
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

            # Apply metadata filters (CHG-004)
            if act_id_filter:
                sql += " AND s.act_id = :act_id"
                params["act_id"] = act_id_filter

            if year_filter is not None:
                sql += " AND a.year = :year"
                params["year"] = year_filter

            if chapter_filter:
                sql += " AND s.chapter ILIKE :chapter"
                params["chapter"] = f"%{chapter_filter}%"

            sql += " ORDER BY rank DESC LIMIT :top_k"

            rows = db.execute(sa_text(sql), params).fetchall()

            # If plainto_tsquery returns no results, try a more permissive approach
            if not rows:
                # Split query into individual words and OR them
                words = query.strip().split()
                if len(words) > 1:
                    or_query = " | ".join(words)

                    if needs_act_join:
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
                            JOIN acts a ON s.act_id = a.id
                            WHERE s.search_vector @@ to_tsquery('english', :query)
                        """
                    else:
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

                    if year_filter is not None:
                        sql_or += " AND a.year = :year"
                        params_or["year"] = year_filter

                    if chapter_filter:
                        sql_or += " AND s.chapter ILIKE :chapter"
                        params_or["chapter"] = f"%{chapter_filter}%"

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

            results.append(
                {
                    "chunk_id": f"{row.id}_pg",  # Distinguish from FAISS chunk IDs
                    "section_id": row.id,
                    "act_id": row.act_id,
                    "section_number": row.number,
                    "section_title": row.title,
                    "chapter": row.chapter or "",
                    "text": text,
                    "score": float(row.rank) if row.rank else 0.0,
                    "source": "postgres",
                }
            )

        return results


# Module-level singleton
_pg_agent: Optional[PostgresSearchAgent] = None


def get_postgres_agent() -> PostgresSearchAgent:
    """Get or create the singleton PostgreSQL search agent."""
    global _pg_agent
    if _pg_agent is None:
        _pg_agent = PostgresSearchAgent()
    return _pg_agent
