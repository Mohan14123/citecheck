"""
Neo4j Knowledge Graph Builder for Legislative Intelligence Platform.

Replaces the old NetworkX graph builder. Creates a rich knowledge graph
in Neo4j with Act, Section, Authority, and Penalty nodes, connected by
CONTAINS, REFERENCES, AMENDS, ENFORCED_BY, and IMPOSES edges.

All operations use Cypher via the neo4j Python driver (CPU-bound).

Usage:
    from ingestion.build_neo4j import build_neo4j_graph
    stats = build_neo4j_graph(sections, entities, cross_refs, act_id, act_name, year)
"""

import logging
import sys
import time
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from neo4j import GraphDatabase

logger = logging.getLogger(__name__)

# Try to import data types
try:
    from ingestion.extract_hierarchy import SectionData
    from ingestion.extract_entities import LegalEntity
except ImportError:
    from extract_hierarchy import SectionData
    from extract_entities import LegalEntity


def _create_constraints(tx):
    """Create uniqueness constraints and indexes on node labels."""
    constraints = [
        "CREATE CONSTRAINT act_id IF NOT EXISTS FOR (a:Act) REQUIRE a.act_id IS UNIQUE",
        "CREATE CONSTRAINT section_id IF NOT EXISTS FOR (s:Section) REQUIRE s.section_id IS UNIQUE",
        "CREATE CONSTRAINT authority_name IF NOT EXISTS FOR (auth:Authority) REQUIRE auth.name IS UNIQUE",
        "CREATE INDEX section_number IF NOT EXISTS FOR (s:Section) ON (s.number)",
        "CREATE INDEX section_act IF NOT EXISTS FOR (s:Section) ON (s.act_id)",
    ]
    for cypher in constraints:
        tx.run(cypher)


def _clear_act_data(tx, act_id: str):
    """Remove all nodes and relationships for a given act (for re-ingestion)."""
    # Delete sections and their relationships first
    tx.run(
        "MATCH (s:Section {act_id: $act_id}) DETACH DELETE s",
        act_id=act_id,
    )
    # Delete the act node
    tx.run(
        "MATCH (a:Act {act_id: $act_id}) DETACH DELETE a",
        act_id=act_id,
    )


def _create_act_node(tx, act_id: str, act_name: str, year: int):
    """Create or merge an Act node."""
    tx.run(
        """
        MERGE (a:Act {act_id: $act_id})
        SET a.name = $act_name,
            a.year = $year,
            a.status = 'active'
        """,
        act_id=act_id,
        act_name=act_name,
        year=year,
    )


def _create_section_nodes(tx, sections: list[SectionData], act_id: str):
    """Batch-create Section nodes with metadata."""
    for section in sections:
        tx.run(
            """
            MERGE (s:Section {section_id: $section_id})
            SET s.act_id = $act_id,
                s.number = $number,
                s.title = $title,
                s.chapter = $chapter,
                s.part = $part,
                s.text_length = $text_length,
                s.status = 'active'
            """,
            section_id=section.id,
            act_id=act_id,
            number=section.number,
            title=section.title,
            chapter=section.chapter or "",
            part=section.part or "",
            text_length=len(section.full_text),
        )


def _create_contains_edges(tx, sections: list[SectionData], act_id: str):
    """Create Act -[CONTAINS]-> Section edges."""
    for section in sections:
        tx.run(
            """
            MATCH (a:Act {act_id: $act_id})
            MATCH (s:Section {section_id: $section_id})
            MERGE (a)-[:CONTAINS]->(s)
            """,
            act_id=act_id,
            section_id=section.id,
        )


def _create_authority_nodes_and_edges(tx, entities: list[LegalEntity]):
    """Create Authority nodes and ENFORCED_BY edges from entity extractions."""
    authority_entities = [e for e in entities if e.label == "AUTHORITY"]

    # Deduplicate authority names
    seen = set()
    for entity in authority_entities:
        name = entity.text.strip()
        if name not in seen and len(name) > 2:
            seen.add(name)
            tx.run(
                """
                MERGE (auth:Authority {name: $name})
                """,
                name=name,
            )

    # Create ENFORCED_BY edges
    for entity in authority_entities:
        name = entity.text.strip()
        if len(name) > 2:
            tx.run(
                """
                MATCH (s:Section {section_id: $section_id})
                MATCH (auth:Authority {name: $name})
                MERGE (s)-[:ENFORCED_BY]->(auth)
                """,
                section_id=entity.section_id,
                name=name,
            )


def _create_penalty_edges(tx, entities: list[LegalEntity]):
    """Create IMPOSES relationships for sections with penalties."""
    penalty_entities = [e for e in entities if e.label == "PENALTY"]

    # Group by section
    section_penalties: dict[str, list[str]] = {}
    for entity in penalty_entities:
        if entity.section_id not in section_penalties:
            section_penalties[entity.section_id] = []
        section_penalties[entity.section_id].append(entity.text.strip())

    for section_id, penalty_texts in section_penalties.items():
        penalty_summary = "; ".join(set(penalty_texts))[:500]
        tx.run(
            """
            MATCH (s:Section {section_id: $section_id})
            MERGE (p:Penalty {section_id: $section_id})
            SET p.description = $description
            MERGE (s)-[:IMPOSES]->(p)
            """,
            section_id=section_id,
            description=penalty_summary,
        )


def _create_reference_edges(
    tx, cross_refs: list[dict], sections: list[SectionData], act_id: str
):
    """
    Create REFERENCES edges between sections based on cross-reference extraction.

    Internal references: Section A references Section B within the same act.
    """
    # Build a lookup: section_number -> section_id (for the current act)
    number_to_id = {s.number: s.id for s in sections}

    internal_count = 0
    for ref in cross_refs:
        if ref["type"] == "internal":
            target_id = number_to_id.get(ref["target_section_number"])
            if target_id and target_id != ref["source_section_id"]:
                tx.run(
                    """
                    MATCH (src:Section {section_id: $source_id})
                    MATCH (tgt:Section {section_id: $target_id})
                    MERGE (src)-[:REFERENCES]->(tgt)
                    """,
                    source_id=ref["source_section_id"],
                    target_id=target_id,
                )
                internal_count += 1

    logger.info(f"Created {internal_count} internal REFERENCES edges")


def build_neo4j_graph(
    sections: list[SectionData],
    entities: list[LegalEntity],
    cross_refs: list[dict],
    act_id: str,
    act_name: str,
    year: int,
    neo4j_uri: str = "bolt://localhost:7687",
    neo4j_user: str = "neo4j",
    neo4j_password: str = "legai_password",
    clear_existing: bool = True,
) -> dict:
    """
    Build a Neo4j knowledge graph from extracted legislative data.

    Creates:
      - Act node
      - Section nodes (with chapter/part metadata)
      - Authority nodes (from AUTHORITY entities)
      - Penalty nodes (from PENALTY entities)
      - CONTAINS edges (Act → Section)
      - ENFORCED_BY edges (Section → Authority)
      - IMPOSES edges (Section → Penalty)
      - REFERENCES edges (Section → Section, from cross-refs)

    Args:
        sections: Extracted sections from hierarchy parser.
        entities: Extracted entities from SpaCy NER.
        cross_refs: Cross-reference dicts from regex extraction.
        act_id: Act identifier slug.
        act_name: Human-readable Act name.
        year: Year of the Act.
        neo4j_uri: Neo4j Bolt URI.
        neo4j_user: Neo4j username.
        neo4j_password: Neo4j password.
        clear_existing: If True, remove existing data for this act first.

    Returns:
        Dict with build statistics.
    """
    if not sections:
        logger.warning("No sections provided for Neo4j graph building.")
        return {"nodes": 0, "edges": 0}

    start_time = time.time()

    logger.info(f"Connecting to Neo4j at {neo4j_uri}...")
    driver = GraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_password))

    try:
        driver.verify_connectivity()
        logger.info("✓ Neo4j connection verified")

        with driver.session() as session:
            # Ensure constraints exist
            session.execute_write(_create_constraints)
            logger.info("✓ Constraints and indexes created")

            # Clear existing data for this act if requested
            if clear_existing:
                session.execute_write(_clear_act_data, act_id)
                logger.info(f"✓ Cleared existing data for {act_id}")

            # Create Act node
            session.execute_write(_create_act_node, act_id, act_name, year)
            logger.info(f"✓ Created Act node: {act_name} ({year})")

            # Create Section nodes (batch for performance)
            batch_size = 100
            for i in range(0, len(sections), batch_size):
                batch = sections[i : i + batch_size]
                session.execute_write(_create_section_nodes, batch, act_id)
            logger.info(f"✓ Created {len(sections)} Section nodes")

            # Create CONTAINS edges
            for i in range(0, len(sections), batch_size):
                batch = sections[i : i + batch_size]
                session.execute_write(_create_contains_edges, batch, act_id)
            logger.info(f"✓ Created {len(sections)} CONTAINS edges")

            # Create Authority nodes and ENFORCED_BY edges
            authority_count = len([e for e in entities if e.label == "AUTHORITY"])
            if authority_count > 0:
                session.execute_write(_create_authority_nodes_and_edges, entities)
                logger.info(
                    f"✓ Created Authority nodes + ENFORCED_BY edges ({authority_count} entities)"
                )

            # Create Penalty nodes and IMPOSES edges
            penalty_count = len([e for e in entities if e.label == "PENALTY"])
            if penalty_count > 0:
                session.execute_write(_create_penalty_edges, entities)
                logger.info(
                    f"✓ Created Penalty nodes + IMPOSES edges ({penalty_count} entities)"
                )

            # Create REFERENCES edges from cross-references
            if cross_refs:
                session.execute_write(
                    _create_reference_edges, cross_refs, sections, act_id
                )

            # Get final counts
            result = session.run(
                """
                MATCH (n)
                WHERE n.act_id = $act_id OR (n:Act AND n.act_id = $act_id)
                RETURN count(n) as node_count
                """,
                act_id=act_id,
            )
            node_count = result.single()["node_count"]

            result = session.run(
                """
                MATCH (s:Section {act_id: $act_id})-[r]-()
                RETURN count(r) as edge_count
                """,
                act_id=act_id,
            )
            edge_count = result.single()["edge_count"]

    finally:
        driver.close()

    elapsed = time.time() - start_time

    stats = {
        "act_id": act_id,
        "sections_count": len(sections),
        "nodes": node_count,
        "edges": edge_count,
        "authority_entities": len([e for e in entities if e.label == "AUTHORITY"]),
        "penalty_entities": len([e for e in entities if e.label == "PENALTY"]),
        "cross_refs": len(cross_refs),
        "build_time_s": round(elapsed, 2),
    }

    logger.info(
        f"Neo4j build complete: {node_count} nodes, {edge_count} edges "
        f"for {act_name} ({elapsed:.1f}s)"
    )

    return stats


if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(
        description="Build Neo4j graph from a legislation file"
    )
    parser.add_argument("--file", required=True, help="Path to markdown/pdf file")
    parser.add_argument("--act-id", required=True, help="Act identifier slug")
    parser.add_argument("--act-name", required=True, help="Human-readable Act name")
    parser.add_argument("--year", type=int, required=True, help="Year of the Act")
    parser.add_argument("--neo4j-uri", default="bolt://localhost:7687")
    parser.add_argument("--neo4j-user", default="neo4j")
    parser.add_argument("--neo4j-password", default="legai_password")
    args = parser.parse_args()

    from ingestion.parse_markdown import parse_markdown
    from ingestion.extract_hierarchy import extract_hierarchy
    from ingestion.extract_entities import (
        extract_entities,
        extract_cross_references_regex,
    )

    raw_text = parse_markdown(args.file)
    sections = extract_hierarchy(raw_text, args.act_id, args.act_name, args.year)
    entities = extract_entities(sections)
    cross_refs = extract_cross_references_regex(sections)

    stats = build_neo4j_graph(
        sections=sections,
        entities=entities,
        cross_refs=cross_refs,
        act_id=args.act_id,
        act_name=args.act_name,
        year=args.year,
        neo4j_uri=args.neo4j_uri,
        neo4j_user=args.neo4j_user,
        neo4j_password=args.neo4j_password,
    )

    print(f"\n{stats}")
