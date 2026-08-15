"""
Neo4j Structural Search Agent for Legislative Intelligence Platform.

Uses Cypher variable-length traversals to find structurally related
legal sections via REFERENCES, ENFORCED_BY, and IMPOSES edges.
Supports graph expansion (CHG-011) to automatically include neighboring
sections in retrieval results.

All operations run on CPU via the Neo4j Python driver.

Usage:
    from backend.app.retrieval.neo4j_search import get_neo4j_agent
    agent = get_neo4j_agent()
    results = agent.search(seed_section_ids=["sec_companies_act_2013_185_0"], max_hops=3)
"""

import logging
import time
from typing import Optional

from neo4j import GraphDatabase

from backend.app.config import get_settings, get_pipeline_config

logger = logging.getLogger(__name__)
settings = get_settings()


class Neo4jSearchAgent:
    """
    Neo4j-based structural retrieval over legislative knowledge graph.

    Traverses REFERENCES, ENFORCED_BY, and IMPOSES edges from seed
    section IDs to discover structurally related legal sections.
    Supports graph expansion (CHG-011) for enriching retrieval context.
    """

    def __init__(self):
        """Initialize Neo4j driver connection."""
        self._driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        # Verify connectivity at init
        try:
            self._driver.verify_connectivity()
            logger.info(f"Neo4jSearchAgent initialized: {settings.NEO4J_URI}")
        except Exception as e:
            logger.error(f"Neo4j connection failed: {e}")
            raise

    def close(self):
        """Close the Neo4j driver."""
        if self._driver:
            self._driver.close()

    def search(
        self,
        seed_section_ids: list[str],
        max_hops: int = 3,
        max_results: int = 20,
    ) -> list[dict]:
        """
        Structural retrieval via Cypher variable-length traversal.

        Starting from seed section IDs, traverses REFERENCES, ENFORCED_BY,
        and IMPOSES edges up to max_hops depth to find related sections.

        Args:
            seed_section_ids: Section IDs to start traversal from.
            max_hops: Maximum traversal depth (1-3 recommended).
            max_results: Maximum number of results to return.

        Returns:
            List of dicts with keys: chunk_id, section_id, act_id,
            section_number, section_title, chapter, text, score, source.
        """
        if not seed_section_ids:
            return []

        # Check config toggle
        pipeline_cfg = get_pipeline_config()
        retrieval_cfg = pipeline_cfg.get("retrieval", {})
        if not retrieval_cfg.get("enable_neo4j", True):
            logger.info("Neo4j search disabled via config.yaml")
            return []

        try:
            start = time.time()

            with self._driver.session() as session:
                # Variable-length traversal from seed nodes
                # Traverse REFERENCES, ENFORCED_BY edges to find related sections
                result = session.run(
                    """
                    UNWIND $seed_ids AS seed_id
                    MATCH (seed:Section {section_id: seed_id})
                    MATCH (seed)-[r:REFERENCES|ENFORCED_BY|IMPOSES*1..2]->(related)
                    WHERE related:Section AND related.section_id <> seed_id
                    WITH DISTINCT related, seed,
                         min(size(r)) AS hop_distance
                    ORDER BY hop_distance ASC
                    LIMIT $max_results
                    RETURN
                        related.section_id AS section_id,
                        related.act_id AS act_id,
                        related.number AS section_number,
                        related.title AS section_title,
                        related.chapter AS chapter,
                        related.text_length AS text_length,
                        hop_distance,
                        seed.section_id AS seed_id
                    LIMIT $max_results
                    """,
                    seed_ids=seed_section_ids,
                    max_results=max_results,
                )

                records = list(result)

            elapsed = time.time() - start
            logger.info(
                f"Neo4j traversal: {len(records)} related sections "
                f"from {len(seed_section_ids)} seeds in {elapsed:.2f}s"
            )

        except Exception as e:
            logger.error(f"Neo4j search failed: {e}")
            return []

        # Check if graph expansion is enabled (CHG-011)
        enable_expansion = retrieval_cfg.get("enable_graph_expansion", True)

        # Convert records to result dicts
        results = []
        seen_ids = set(seed_section_ids)  # Avoid returning seeds

        for record in records:
            section_id = record["section_id"]
            if section_id in seen_ids:
                continue
            seen_ids.add(section_id)

            # Score based on hop distance (closer = higher score)
            hop_distance = record["hop_distance"]
            score = 1.0 / (1.0 + hop_distance)

            results.append(
                {
                    "chunk_id": f"{section_id}_neo4j",
                    "section_id": section_id,
                    "act_id": record["act_id"] or "",
                    "section_number": record["section_number"] or "",
                    "section_title": record["section_title"] or "",
                    "chapter": record["chapter"] or "",
                    "text": "",  # Neo4j doesn't store full text — will be enriched by RRF
                    "score": score,
                    "source": "neo4j",
                }
            )

        # Graph expansion (CHG-011): get 1-hop neighbors of traversal results
        if enable_expansion and results:
            expansion_ids = [r["section_id"] for r in results[:5]]
            expanded = self._expand_neighbors(expansion_ids, seen_ids)
            results.extend(expanded)
            if expanded:
                logger.info(f"Graph expansion: +{len(expanded)} neighbors")

        # Hydrate empty text from PostgreSQL so reranker/LLM get full context
        results_to_hydrate = [r for r in results if not r.get("text")]
        if results_to_hydrate:
            self._hydrate_text(results_to_hydrate)

        return results[:max_results]

    def _hydrate_text(self, results: list[dict]) -> None:
        """
        Fetch full_text from PostgreSQL for Neo4j results with empty text.

        Neo4j stores graph structure, not full document text. Without
        hydration, the reranker skips these results and the LLM receives
        empty context chunks.
        """
        section_ids = [r["section_id"] for r in results if r.get("section_id")]
        if not section_ids:
            return

        try:
            from backend.app.database import SessionLocal
            from sqlalchemy import text as sa_text

            db = SessionLocal()
            try:
                placeholders = ", ".join(f":id_{i}" for i in range(len(section_ids)))
                params = {f"id_{i}": sid for i, sid in enumerate(section_ids)}
                rows = db.execute(
                    sa_text(
                        f"SELECT id, full_text FROM sections WHERE id IN ({placeholders})"
                    ),
                    params,
                ).fetchall()

                text_map = {row.id: row.full_text for row in rows}
                hydrated_count = 0
                for r in results:
                    sid = r.get("section_id", "")
                    if sid in text_map and not r.get("text"):
                        r["text"] = text_map[sid]
                        hydrated_count += 1

                if hydrated_count:
                    logger.info(f"Hydrated {hydrated_count} Neo4j results with PG text")
            finally:
                db.close()
        except Exception as e:
            logger.warning(f"Neo4j text hydration from PG failed: {e}")

    def _expand_neighbors(
        self,
        section_ids: list[str],
        exclude_ids: set[str],
        max_neighbors: int = 10,
    ) -> list[dict]:
        """
        Expand graph by fetching immediate neighbors of given sections (CHG-011).

        Only fetches 1-hop neighbors not already in the result set.
        """
        if not section_ids:
            return []

        try:
            with self._driver.session() as session:
                result = session.run(
                    """
                    UNWIND $section_ids AS sid
                    MATCH (s:Section {section_id: sid})-[:REFERENCES|ENFORCED_BY]-(neighbor:Section)
                    WHERE NOT neighbor.section_id IN $exclude_ids
                    WITH DISTINCT neighbor
                    RETURN
                        neighbor.section_id AS section_id,
                        neighbor.act_id AS act_id,
                        neighbor.number AS section_number,
                        neighbor.title AS section_title,
                        neighbor.chapter AS chapter
                    LIMIT $max_neighbors
                    """,
                    section_ids=section_ids,
                    exclude_ids=list(exclude_ids),
                    max_neighbors=max_neighbors,
                )

                records = list(result)

        except Exception as e:
            logger.error(f"Neo4j graph expansion failed: {e}")
            return []

        neighbors = []
        for record in records:
            section_id = record["section_id"]
            if section_id in exclude_ids:
                continue

            neighbors.append(
                {
                    "chunk_id": f"{section_id}_neo4j_exp",
                    "section_id": section_id,
                    "act_id": record["act_id"] or "",
                    "section_number": record["section_number"] or "",
                    "section_title": record["section_title"] or "",
                    "chapter": record["chapter"] or "",
                    "text": "",
                    "score": 0.1,  # Low score for expansion results
                    "source": "neo4j",
                }
            )

        return neighbors

    def search_by_query(
        self,
        query: str,
        act_id_filter: Optional[str] = None,
        top_k: int = 20,
    ) -> list[dict]:
        """
        Text-based search on Neo4j section titles and numbers.

        Used for direct graph queries in amendment/compliance flows
        where we want to find specific sections by their title or number.

        Args:
            query: Search text (matched against section title/number).
            act_id_filter: Optional filter to restrict to a specific act.
            top_k: Number of results to return.

        Returns:
            List of result dicts.
        """
        if not query.strip():
            return []

        try:
            with self._driver.session() as session:
                if act_id_filter:
                    cypher = """
                        MATCH (s:Section {act_id: $act_id})
                        WHERE (toLower(s.title) CONTAINS toLower($query)
                               OR s.number CONTAINS $query)
                    """
                    params = {"query": query, "top_k": top_k, "act_id": act_id_filter}
                else:
                    cypher = """
                        MATCH (s:Section)
                        WHERE (toLower(s.title) CONTAINS toLower($query)
                               OR s.number CONTAINS $query)
                    """
                    params = {"query": query, "top_k": top_k}

                cypher += """
                    RETURN
                        s.section_id AS section_id,
                        s.act_id AS act_id,
                        s.number AS section_number,
                        s.title AS section_title,
                        s.chapter AS chapter
                    LIMIT $top_k
                """

                result = session.run(cypher, **params)
                records = list(result)

        except Exception as e:
            logger.error(f"Neo4j query search failed: {e}")
            return []

        return [
            {
                "chunk_id": f"{r['section_id']}_neo4j",
                "section_id": r["section_id"],
                "act_id": r["act_id"] or "",
                "section_number": r["section_number"] or "",
                "section_title": r["section_title"] or "",
                "chapter": r["chapter"] or "",
                "text": "",
                "score": 0.5,
                "source": "neo4j",
            }
            for r in records
        ]


# Module-level singleton
_neo4j_agent: Optional[Neo4jSearchAgent] = None


def get_neo4j_agent() -> Neo4jSearchAgent:
    """Get or create the singleton Neo4j search agent."""
    global _neo4j_agent
    if _neo4j_agent is None:
        _neo4j_agent = Neo4jSearchAgent()
    return _neo4j_agent
