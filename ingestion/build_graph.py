"""
NetworkX Graph Builder for Legislative Intelligence Platform.

Builds a legal knowledge graph from extracted sections and entities:
  - Act nodes with metadata (name, year, status)
  - Section nodes with metadata (number, title, chapter)
  - CONTAINS edges (Act → Section)
  - REFERENCES edges (Section → Section) from cross-references
  - IMPOSES edges for penalty/obligation relationships
  - ENFORCED_BY edges linking penalties to authorities

Persisted as GraphML for disk storage (no server needed).

Usage:
    from ingestion.build_graph import build_legal_graph
    graph = build_legal_graph(sections, entities, cross_refs,
                              output_path="data/legal_graph.graphml")
"""

import logging
from pathlib import Path
from typing import Optional

import networkx as nx

logger = logging.getLogger(__name__)

# Try to import types
try:
    from ingestion.extract_hierarchy import SectionData
    from ingestion.extract_entities import LegalEntity
except ImportError:
    from extract_hierarchy import SectionData
    from extract_entities import LegalEntity


def build_legal_graph(
    sections: list[SectionData],
    entities: list[LegalEntity],
    cross_refs: Optional[list[dict]] = None,
    act_id: str = "",
    act_name: str = "",
    year: Optional[int] = None,
    output_path: str = "data/legal_graph.graphml",
) -> nx.DiGraph:
    """
    Build a directed legal knowledge graph.

    Node types: Act, Section, Authority, Obligation, Penalty
    Edge types: CONTAINS, REFERENCES, IMPOSES, ENFORCED_BY, HAS_PENALTY

    Args:
        sections: Extracted sections from hierarchy extractor.
        entities: Extracted entities from entity extractor.
        cross_refs: Cross-reference relationships (from regex or SpaCy).
        act_id: Act identifier slug.
        act_name: Human-readable Act name.
        year: Year of the Act.
        output_path: Path to save GraphML file.

    Returns:
        NetworkX DiGraph with the legal knowledge graph.
    """
    G = nx.DiGraph()

    logger.info(f"Building legal graph for {act_id}...")

    # --- Step 1: Add Act node ---
    G.add_node(
        act_id,
        node_type="Act",
        name=act_name or act_id,
        year=year or 0,
        status="active",
    )
    logger.info(f"Added Act node: {act_id}")

    # --- Step 2: Add Section nodes + CONTAINS edges ---
    for section in sections:
        G.add_node(
            section.id,
            node_type="Section",
            number=section.number,
            title=section.title,
            chapter=section.chapter or "",
            part=section.part or "",
            text_length=len(section.full_text),
        )
        # Act → Section (CONTAINS)
        G.add_edge(act_id, section.id, edge_type="CONTAINS")

    logger.info(f"Added {len(sections)} Section nodes with CONTAINS edges")

    # --- Step 3: Build entity-based edges ---
    # Group entities by section for efficient processing
    entities_by_section: dict[str, list[LegalEntity]] = {}
    for entity in entities:
        if entity.section_id not in entities_by_section:
            entities_by_section[entity.section_id] = []
        entities_by_section[entity.section_id].append(entity)

    # Track unique authorities and create nodes
    authority_nodes: set[str] = set()
    obligation_count = 0
    penalty_count = 0

    for section_id, section_entities in entities_by_section.items():
        section_authorities = set()
        section_has_penalty = False
        section_has_obligation = False

        for entity in section_entities:
            if entity.label == "AUTHORITY":
                auth_key = entity.text.lower().strip()
                if auth_key not in authority_nodes:
                    authority_nodes.add(auth_key)
                    G.add_node(
                        f"auth_{auth_key.replace(' ', '_')}",
                        node_type="Authority",
                        name=entity.text,
                    )
                section_authorities.add(auth_key)

            elif entity.label == "PENALTY":
                section_has_penalty = True
                penalty_count += 1

            elif entity.label == "OBLIGATION":
                section_has_obligation = True
                obligation_count += 1

        # Add edges: Section -ENFORCED_BY-> Authority
        for auth in section_authorities:
            auth_node = f"auth_{auth.replace(' ', '_')}"
            if G.has_node(section_id):
                G.add_edge(section_id, auth_node, edge_type="ENFORCED_BY")

        # Add metadata to section node
        if G.has_node(section_id):
            G.nodes[section_id]["has_penalty"] = section_has_penalty
            G.nodes[section_id]["has_obligation"] = section_has_obligation

    logger.info(
        f"Added {len(authority_nodes)} Authority nodes, "
        f"{obligation_count} obligations, {penalty_count} penalties"
    )

    # --- Step 4: Add REFERENCES edges from cross-references ---
    ref_count = 0
    if cross_refs:
        # Build a lookup: section_number → section_id
        section_lookup: dict[str, str] = {}
        for section in sections:
            section_lookup[section.number] = section.id

        for ref in cross_refs:
            source_id = ref["source_section_id"]
            target_num = ref["target_section_number"]

            # Only add internal references (within same act)
            if ref.get("type") == "internal" and target_num in section_lookup:
                target_id = section_lookup[target_num]
                if G.has_node(source_id) and G.has_node(target_id):
                    if not G.has_edge(source_id, target_id):
                        G.add_edge(
                            source_id, target_id,
                            edge_type="REFERENCES",
                            target_section=target_num,
                        )
                        ref_count += 1

    logger.info(f"Added {ref_count} REFERENCES edges")

    # --- Step 5: Persist ---
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    nx.write_graphml(G, output_path)

    # Summary stats
    node_types = {}
    for _, data in G.nodes(data=True):
        nt = data.get("node_type", "Unknown")
        node_types[nt] = node_types.get(nt, 0) + 1

    edge_types = {}
    for _, _, data in G.edges(data=True):
        et = data.get("edge_type", "Unknown")
        edge_types[et] = edge_types.get(et, 0) + 1

    logger.info(f"Graph saved to {output_path}")
    logger.info(f"  Nodes: {G.number_of_nodes()} — {node_types}")
    logger.info(f"  Edges: {G.number_of_edges()} — {edge_types}")

    return G


def load_graph(path: str = "data/legal_graph.graphml") -> nx.DiGraph:
    """Load a persisted legal graph from GraphML."""
    return nx.read_graphml(path)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python build_graph.py <text_file> <act_id> [act_name] [year]")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)

    from pathlib import Path
    try:
        from ingestion.extract_hierarchy import extract_hierarchy
        from ingestion.extract_entities import extract_cross_references_regex
    except ImportError:
        from extract_hierarchy import extract_hierarchy
        from extract_entities import extract_cross_references_regex

    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    act_id = sys.argv[2]
    act_name = sys.argv[3] if len(sys.argv) > 3 else act_id
    year = int(sys.argv[4]) if len(sys.argv) > 4 else None

    sections = extract_hierarchy(text, act_id)

    # Use fast regex cross-refs (no SpaCy needed)
    cross_refs = extract_cross_references_regex(sections)

    # For this standalone test, skip full SpaCy entity extraction
    # (it takes time to load the model)
    graph = build_legal_graph(
        sections=sections,
        entities=[],  # Skip entities for quick test
        cross_refs=cross_refs,
        act_id=act_id,
        act_name=act_name,
        year=year,
    )

    print(f"\n--- Graph Summary ---")
    print(f"Nodes: {graph.number_of_nodes()}")
    print(f"Edges: {graph.number_of_edges()}")
