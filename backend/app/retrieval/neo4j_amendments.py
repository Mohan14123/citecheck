"""
Neo4j Amendments Agent for Legislative Intelligence Platform.

Handles graph traversal for AMENDS edges to trace amendment histories
of specific sections.
"""

import logging
from typing import Optional

from neo4j import GraphDatabase

from backend.app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Neo4jAmendmentsAgent:
    """Agent for tracing amendment history via Neo4j."""

    def __init__(
        self,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self.uri = uri or settings.NEO4J_URI
        self.user = user or settings.NEO4J_USER
        self.password = password or settings.NEO4J_PASSWORD
        self.driver = None
        self._connect()

    def _connect(self):
        try:
            self.driver = GraphDatabase.driver(
                self.uri, auth=(self.user, self.password)
            )
            self.driver.verify_connectivity()
            logger.info("Neo4j Amendments Agent connected")
        except Exception as e:
            logger.error(f"Neo4j Amendments Agent connection failed: {e}")
            self.driver = None

    def get_amendments(self, section_id: str) -> list[dict]:
        """
        Traverse AMENDS edges to get the amendment history of a section.

        Matches: (a:Act)-[r:AMENDS]->(s:Section)
        """
        if not self.driver:
            logger.error("No Neo4j driver available")
            return []

        query = """
        MATCH (s:Section {section_id: $section_id})<-[r:AMENDS]-(a:Act)
        RETURN a.act_id AS act_id,
               a.name AS act_name,
               r.change_type AS change_type,
               r.previous_text AS previous_text,
               r.amended_text AS amended_text,
               r.effective_date AS effective_date
        ORDER BY r.effective_date DESC
        """

        try:
            with self.driver.session() as session:
                result = session.run(query, section_id=section_id)
                amendments = []
                for record in result:
                    amendments.append(
                        {
                            "amending_act_id": record["act_id"],
                            "amending_act_name": record["act_name"],
                            "change_type": record["change_type"],
                            "previous_text": record["previous_text"],
                            "amended_text": record["amended_text"],
                            "effective_date": (
                                str(record["effective_date"])
                                if record["effective_date"]
                                else None
                            ),
                        }
                    )
                return amendments
        except Exception as e:
            logger.error(f"Neo4j amendment traversal failed: {e}")
            return []

    def close(self):
        if self.driver:
            self.driver.close()


_neo4j_amendments_agent = None


def get_neo4j_amendments_agent() -> Neo4jAmendmentsAgent:
    global _neo4j_amendments_agent
    if _neo4j_amendments_agent is None:
        _neo4j_amendments_agent = Neo4jAmendmentsAgent()
    return _neo4j_amendments_agent
