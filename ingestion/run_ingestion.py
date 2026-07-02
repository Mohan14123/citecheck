"""
Ingestion Orchestrator for Legislative Intelligence Platform (Enterprise Edition).

Orchestrates the full ingestion pipeline targeting the Enterprise RAG stack:
  1. Parse input (PDF or Markdown)
  2. Extract hierarchy (chapters, parts, sections)
  3. Extract entities (obligations, penalties, authorities, cross-refs)
  4. Hierarchical chunking (structure-aware, CHG-001 + CHG-002)
  5. Write to PostgreSQL (document store)
  6. Build Qdrant index (BGE-M3 vectors + metadata payloads)
  7. Build Neo4j graph (knowledge graph with Cypher)
  8. Cross-store validation

CLI Usage:
    python ingestion/run_ingestion.py \\
        --file data/companies_act_2013.md \\
        --act-name "Companies Act 2013" \\
        --act-id companies_act_2013 \\
        --year 2013
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.parse_pdf import parse_pdf
from ingestion.parse_markdown import parse_markdown
from ingestion.extract_hierarchy import extract_hierarchy, SectionData
from ingestion.extract_entities import (
    extract_entities,
    extract_cross_references_regex,
    LegalEntity,
    _load_nlp,
)
from ingestion.hierarchical_chunker import hierarchical_chunk, LegalChunk

logger = logging.getLogger(__name__)


def _detect_format(file_path: str) -> str:
    """Auto-detect file format from extension."""
    ext = Path(file_path).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    elif ext in (".md", ".markdown", ".txt"):
        return "markdown"
    else:
        raise ValueError(f"Unknown file format: {ext}. Use --format to specify.")


def run_ingestion(
    file_path: str,
    act_name: str,
    act_id: str,
    year: int,
    format: str = "auto",
    data_dir: str = "data",
    skip_entities: bool = False,
    skip_db: bool = False,
    skip_qdrant: bool = False,
    skip_neo4j: bool = False,
    qdrant_url: str = "http://localhost:6333",
    qdrant_collection: str = "legal_chunks",
    neo4j_uri: str = "bolt://localhost:7687",
    neo4j_user: str = "neo4j",
    neo4j_password: str = "legai_password",
    max_chunk_chars: int = 2000,
) -> dict:
    """
    Run the full Enterprise ingestion pipeline.

    Args:
        file_path: Path to the source file (PDF or Markdown).
        act_name: Human-readable Act name.
        act_id: Slug identifier for the Act.
        year: Year of the Act.
        format: Input format ("pdf", "markdown", or "auto").
        data_dir: Directory for output files.
        skip_entities: If True, skip SpaCy entity extraction.
        skip_db: If True, skip PostgreSQL write.
        skip_qdrant: If True, skip Qdrant vector index build.
        skip_neo4j: If True, skip Neo4j graph build.
        qdrant_url: Qdrant server URL.
        qdrant_collection: Qdrant collection name.
        neo4j_uri: Neo4j Bolt URI.
        neo4j_user: Neo4j username.
        neo4j_password: Neo4j password.
        max_chunk_chars: Max characters per chunk before splitting.

    Returns:
        Dict with pipeline stats and validation results.
    """
    pipeline_start = time.time()
    stats = {"act_id": act_id, "act_name": act_name, "year": year}

    # ══════════════════════════════════════════════════════════
    # STAGE 1: Parse
    # ══════════════════════════════════════════════════════════
    stage_start = time.time()
    logger.info("=" * 60)
    logger.info(f"STAGE 1: Parsing {file_path}")
    logger.info("=" * 60)

    if format == "auto":
        format = _detect_format(file_path)

    if format == "pdf":
        raw_text = parse_pdf(file_path)
    elif format == "markdown":
        raw_text = parse_markdown(file_path)
    else:
        raise ValueError(f"Unknown format: {format}")

    stats["parse_chars"] = len(raw_text)
    stats["parse_lines"] = len(raw_text.splitlines())
    stats["parse_time_s"] = round(time.time() - stage_start, 2)
    logger.info(f"Parsed {stats['parse_chars']} chars in {stats['parse_time_s']}s")

    # ══════════════════════════════════════════════════════════
    # STAGE 2: Hierarchy Extraction
    # ══════════════════════════════════════════════════════════
    stage_start = time.time()
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 2: Extracting hierarchy")
    logger.info("=" * 60)

    sections = extract_hierarchy(raw_text, act_id, act_name, year)

    stats["sections_count"] = len(sections)
    stats["hierarchy_time_s"] = round(time.time() - stage_start, 2)
    logger.info(f"Extracted {len(sections)} sections in {stats['hierarchy_time_s']}s")

    if not sections:
        logger.error("No sections extracted — aborting pipeline.")
        return stats

    # ══════════════════════════════════════════════════════════
    # STAGE 3: Entity Extraction
    # ══════════════════════════════════════════════════════════
    stage_start = time.time()
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 3: Extracting entities")
    logger.info("=" * 60)

    entities: list[LegalEntity] = []
    cross_refs: list[dict] = []

    if skip_entities:
        logger.info("Skipping SpaCy entity extraction (--skip-entities flag)")
    else:
        nlp = _load_nlp()
        entities = extract_entities(sections, nlp=nlp)

    # Always run fast regex cross-reference extraction
    cross_refs = extract_cross_references_regex(sections)

    stats["entities_count"] = len(entities)
    stats["cross_refs_count"] = len(cross_refs)
    stats["entity_time_s"] = round(time.time() - stage_start, 2)

    # Entity breakdown by label
    label_counts: dict[str, int] = {}
    for e in entities:
        label_counts[e.label] = label_counts.get(e.label, 0) + 1
    stats["entity_labels"] = label_counts

    logger.info(
        f"Extracted {len(entities)} entities + {len(cross_refs)} cross-refs "
        f"in {stats['entity_time_s']}s"
    )

    # ══════════════════════════════════════════════════════════
    # STAGE 4: Hierarchical Chunking (CHG-001 + CHG-002)
    # ══════════════════════════════════════════════════════════
    stage_start = time.time()
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 4: Hierarchical chunking")
    logger.info("=" * 60)

    chunks = hierarchical_chunk(sections, act_id, act_name, year, max_chunk_chars)

    stats["chunks_count"] = len(chunks)
    stats["chunking_time_s"] = round(time.time() - stage_start, 2)
    logger.info(f"Created {len(chunks)} chunks in {stats['chunking_time_s']}s")

    # ══════════════════════════════════════════════════════════
    # STAGE 5: PostgreSQL Write
    # ══════════════════════════════════════════════════════════
    if not skip_db:
        stage_start = time.time()
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 5: Writing to PostgreSQL")
        logger.info("=" * 60)

        try:
            from ingestion.db_writer import write_to_postgres
            db_stats = write_to_postgres(
                sections=sections,
                act_id=act_id,
                act_name=act_name,
                year=year,
            )
            stats["db_sections_inserted"] = db_stats.get("sections_inserted", 0)
            stats["db_sections_updated"] = db_stats.get("sections_updated", 0)
            stats["db_time_s"] = round(time.time() - stage_start, 2)
            logger.info(
                f"PostgreSQL: {stats['db_sections_inserted']} inserted, "
                f"{stats['db_sections_updated']} updated in {stats['db_time_s']}s"
            )
        except Exception as e:
            logger.error(f"PostgreSQL write failed: {e}")
            stats["db_error"] = str(e)
    else:
        logger.info("Skipping PostgreSQL write (--skip-db flag)")

    # ══════════════════════════════════════════════════════════
    # STAGE 6: Qdrant Vector Index Build
    # ══════════════════════════════════════════════════════════
    if not skip_qdrant:
        stage_start = time.time()
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 6: Building Qdrant vector index (BGE-M3)")
        logger.info("=" * 60)

        try:
            from ingestion.build_qdrant import build_qdrant_index
            qdrant_stats = build_qdrant_index(
                chunks=chunks,
                qdrant_url=qdrant_url,
                collection_name=qdrant_collection,
            )
            stats["qdrant_vectors"] = qdrant_stats.get("vectors_upserted", 0)
            stats["qdrant_dim"] = qdrant_stats.get("embedding_dim", 0)
            stats["qdrant_time_s"] = round(time.time() - stage_start, 2)
            logger.info(
                f"Qdrant: {stats['qdrant_vectors']} vectors in {stats['qdrant_time_s']}s"
            )
        except Exception as e:
            logger.error(f"Qdrant build failed: {e}")
            stats["qdrant_error"] = str(e)
    else:
        logger.info("Skipping Qdrant build (--skip-qdrant flag)")
        stats["qdrant_vectors"] = 0

    # ══════════════════════════════════════════════════════════
    # STAGE 7: Neo4j Knowledge Graph Build
    # ══════════════════════════════════════════════════════════
    if not skip_neo4j:
        stage_start = time.time()
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 7: Building Neo4j knowledge graph")
        logger.info("=" * 60)

        try:
            from ingestion.build_neo4j import build_neo4j_graph
            neo4j_stats = build_neo4j_graph(
                sections=sections,
                entities=entities,
                cross_refs=cross_refs,
                act_id=act_id,
                act_name=act_name,
                year=year,
                neo4j_uri=neo4j_uri,
                neo4j_user=neo4j_user,
                neo4j_password=neo4j_password,
            )
            stats["neo4j_nodes"] = neo4j_stats.get("nodes", 0)
            stats["neo4j_edges"] = neo4j_stats.get("edges", 0)
            stats["neo4j_time_s"] = round(time.time() - stage_start, 2)
            logger.info(
                f"Neo4j: {stats['neo4j_nodes']} nodes, "
                f"{stats['neo4j_edges']} edges in {stats['neo4j_time_s']}s"
            )
        except Exception as e:
            logger.error(f"Neo4j build failed: {e}")
            stats["neo4j_error"] = str(e)
    else:
        logger.info("Skipping Neo4j build (--skip-neo4j flag)")
        stats["neo4j_nodes"] = 0
        stats["neo4j_edges"] = 0

    # ══════════════════════════════════════════════════════════
    # STAGE 8: Cross-Store Validation
    # ══════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 8: Cross-store validation")
    logger.info("=" * 60)

    validation = _validate(
        sections_count=len(sections),
        chunks_count=len(chunks),
        qdrant_vectors=stats.get("qdrant_vectors", 0),
        neo4j_nodes=stats.get("neo4j_nodes", 0),
        act_id=act_id if not skip_db else None,
        skip_qdrant=skip_qdrant,
        skip_neo4j=skip_neo4j,
    )
    stats["validation"] = validation

    # ══════════════════════════════════════════════════════════
    # Final Summary
    # ══════════════════════════════════════════════════════════
    total_time = round(time.time() - pipeline_start, 2)
    stats["total_time_s"] = total_time

    logger.info("")
    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE")
    logger.info("=" * 60)
    logger.info(f"  Act: {act_name} ({year})")
    logger.info(f"  Sections extracted: {stats['sections_count']}")
    logger.info(f"  Chunks created: {stats['chunks_count']}")
    logger.info(f"  Entities extracted: {stats['entities_count']}")
    logger.info(f"  Cross-references: {stats['cross_refs_count']}")
    logger.info(f"  Qdrant vectors: {stats.get('qdrant_vectors', 'skipped')}")
    logger.info(f"  Neo4j nodes: {stats.get('neo4j_nodes', 'skipped')}")
    logger.info(f"  Neo4j edges: {stats.get('neo4j_edges', 'skipped')}")
    logger.info(f"  Total time: {total_time}s")
    logger.info(f"  Validation: {'PASS ✓' if validation['passed'] else 'FAIL ✗'}")

    if not validation["passed"]:
        for issue in validation.get("issues", []):
            logger.warning(f"  ⚠ {issue}")

    return stats


def _validate(
    sections_count: int,
    chunks_count: int,
    qdrant_vectors: int,
    neo4j_nodes: int,
    act_id: str = None,
    skip_qdrant: bool = False,
    skip_neo4j: bool = False,
) -> dict:
    """
    Validate consistency across data stores.

    Checks:
    - Qdrant vectors == chunks
    - Neo4j has at least sections_count + 1 (act node) nodes
    - PostgreSQL section count == extracted sections
    """
    issues = []

    # Qdrant should have exactly as many vectors as chunks
    if not skip_qdrant:
        if qdrant_vectors != chunks_count:
            issues.append(
                f"Qdrant vectors ({qdrant_vectors}) != chunks ({chunks_count})"
            )

    # Neo4j should have at least sections + 1 (act node) nodes
    if not skip_neo4j:
        min_expected = sections_count + 1  # sections + act node
        if neo4j_nodes < min_expected:
            issues.append(
                f"Neo4j nodes ({neo4j_nodes}) < expected minimum ({min_expected})"
            )

    # PostgreSQL section count
    if act_id:
        try:
            from ingestion.db_writer import get_postgres_counts
            pg_counts = get_postgres_counts(act_id)
            if not pg_counts["act_exists"]:
                issues.append(f"PostgreSQL: Act '{act_id}' not found")
            elif pg_counts["section_count"] != sections_count:
                issues.append(
                    f"PostgreSQL sections ({pg_counts['section_count']}) != "
                    f"extracted sections ({sections_count})"
                )
        except Exception as e:
            issues.append(f"PostgreSQL validation failed: {e}")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "sections_count": sections_count,
        "chunks_count": chunks_count,
        "qdrant_vectors": qdrant_vectors,
        "neo4j_nodes": neo4j_nodes,
    }


def main():
    parser = argparse.ArgumentParser(
        description="LegAI Enterprise Ingestion — Ingest legislation into Qdrant + Neo4j + PostgreSQL"
    )
    parser.add_argument(
        "--file", required=True,
        help="Path to the source file (PDF or Markdown)"
    )
    parser.add_argument(
        "--act-name", required=True,
        help="Human-readable Act name (e.g., 'Companies Act 2013')"
    )
    parser.add_argument(
        "--act-id", default=None,
        help="Slug identifier (auto-generated from act-name if not provided)"
    )
    parser.add_argument(
        "--year", type=int, required=True,
        help="Year of the Act"
    )
    parser.add_argument(
        "--format", choices=["pdf", "markdown", "auto"], default="auto",
        help="Input file format (default: auto-detect from extension)"
    )
    parser.add_argument(
        "--data-dir", default="data",
        help="Directory for output files (default: data/)"
    )
    parser.add_argument(
        "--skip-entities", action="store_true",
        help="Skip SpaCy entity extraction (faster, but no entity data)"
    )
    parser.add_argument(
        "--skip-db", action="store_true",
        help="Skip PostgreSQL write"
    )
    parser.add_argument(
        "--skip-qdrant", action="store_true",
        help="Skip Qdrant vector index build"
    )
    parser.add_argument(
        "--skip-neo4j", action="store_true",
        help="Skip Neo4j graph build"
    )
    parser.add_argument(
        "--qdrant-url", default="http://localhost:6333",
        help="Qdrant server URL"
    )
    parser.add_argument(
        "--qdrant-collection", default="legal_chunks",
        help="Qdrant collection name"
    )
    parser.add_argument(
        "--neo4j-uri", default="bolt://localhost:7687",
        help="Neo4j Bolt URI"
    )
    parser.add_argument(
        "--neo4j-user", default="neo4j",
        help="Neo4j username"
    )
    parser.add_argument(
        "--neo4j-password", default="legai_password",
        help="Neo4j password"
    )
    parser.add_argument(
        "--max-chunk-chars", type=int, default=2000,
        help="Maximum characters per chunk before splitting"
    )

    args = parser.parse_args()

    # Auto-generate act_id from act_name if not provided
    if args.act_id is None:
        import re
        args.act_id = re.sub(r"[^a-z0-9]+", "_", args.act_name.lower()).strip("_")

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    stats = run_ingestion(
        file_path=args.file,
        act_name=args.act_name,
        act_id=args.act_id,
        year=args.year,
        format=args.format,
        data_dir=args.data_dir,
        skip_entities=args.skip_entities,
        skip_db=args.skip_db,
        skip_qdrant=args.skip_qdrant,
        skip_neo4j=args.skip_neo4j,
        qdrant_url=args.qdrant_url,
        qdrant_collection=args.qdrant_collection,
        neo4j_uri=args.neo4j_uri,
        neo4j_user=args.neo4j_user,
        neo4j_password=args.neo4j_password,
        max_chunk_chars=args.max_chunk_chars,
    )

    # Save stats to JSON
    stats_path = Path(args.data_dir) / f"{args.act_id}_ingestion_stats.json"
    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)
    logger.info(f"Stats saved to {stats_path}")


if __name__ == "__main__":
    main()
