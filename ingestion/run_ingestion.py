"""
Ingestion Orchestrator for Legislative Intelligence Platform.

Orchestrates the full ingestion pipeline:
  1. Parse input (PDF or Markdown)
  2. Extract hierarchy (chapters, parts, sections)
  3. Extract entities (obligations, penalties, authorities, cross-refs)
  4. Build FAISS index (vector embeddings + metadata)
  5. Build NetworkX graph (legal knowledge graph)
  6. Validate (cross-store count consistency)

CLI Usage:
    python ingestion/run_ingestion.py \\
        --file data/companies_act_2013.md \\
        --act-name "Companies Act 2013" \\
        --act-id companies_act_2013 \\
        --year 2013 \\
        --format markdown
"""

import argparse
import json
import logging
import sqlite3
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
from ingestion.build_faiss import build_faiss_index
from ingestion.build_graph import build_legal_graph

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
) -> dict:
    """
    Run the full ingestion pipeline.

    Args:
        file_path: Path to the source file (PDF or Markdown).
        act_name: Human-readable Act name.
        act_id: Slug identifier for the Act.
        year: Year of the Act.
        format: Input format ("pdf", "markdown", or "auto").
        data_dir: Directory for output files.
        skip_entities: If True, skip SpaCy entity extraction (faster).
        skip_db: If True, skip PostgreSQL write (run without database).

    Returns:
        Dict with pipeline stats and validation results.
    """
    pipeline_start = time.time()
    stats = {"act_id": act_id, "act_name": act_name, "year": year}

    # === Stage 1: Parse ===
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

    # === Stage 2: Hierarchy Extraction ===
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

    # === Stage 3: Entity Extraction ===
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

    # === Stage 3.5: PostgreSQL Write ===
    if not skip_db:
        stage_start = time.time()
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 3.5: Writing to PostgreSQL")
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

    # === Stage 4: FAISS Index Build ===
    stage_start = time.time()
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 4: Building FAISS index")
    logger.info("=" * 60)

    faiss_stats = build_faiss_index(
        sections,
        index_path=f"{data_dir}/faiss_index.bin",
        metadata_db=f"{data_dir}/chunk_metadata.db",
    )

    stats["faiss_chunks"] = faiss_stats.get("total_chunks", 0)
    stats["faiss_dim"] = faiss_stats.get("embedding_dim", 0)
    stats["faiss_time_s"] = round(time.time() - stage_start, 2)
    logger.info(f"FAISS index: {stats['faiss_chunks']} chunks in {stats['faiss_time_s']}s")

    # === Stage 5: NetworkX Graph Build ===
    stage_start = time.time()
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 5: Building legal knowledge graph")
    logger.info("=" * 60)

    graph = build_legal_graph(
        sections=sections,
        entities=entities,
        cross_refs=cross_refs,
        act_id=act_id,
        act_name=act_name,
        year=year,
        output_path=f"{data_dir}/legal_graph.graphml",
    )

    stats["graph_nodes"] = graph.number_of_nodes()
    stats["graph_edges"] = graph.number_of_edges()
    stats["graph_time_s"] = round(time.time() - stage_start, 2)
    logger.info(f"Graph: {stats['graph_nodes']} nodes, {stats['graph_edges']} edges")

    # === Stage 6: Validation ===
    logger.info("")
    logger.info("=" * 60)
    logger.info("STAGE 6: Validation")
    logger.info("=" * 60)

    validation = _validate(
        sections_count=len(sections),
        faiss_chunks=stats["faiss_chunks"],
        graph_nodes=stats["graph_nodes"],
        graph_section_nodes=sum(
            1 for _, d in graph.nodes(data=True)
            if d.get("node_type") == "Section"
        ),
        metadata_db=f"{data_dir}/chunk_metadata.db",
        act_id=act_id if not skip_db else None,
    )
    stats["validation"] = validation

    # === Final Summary ===
    total_time = round(time.time() - pipeline_start, 2)
    stats["total_time_s"] = total_time

    logger.info("")
    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE")
    logger.info("=" * 60)
    logger.info(f"  Act: {act_name} ({year})")
    logger.info(f"  Sections extracted: {stats['sections_count']}")
    logger.info(f"  Entities extracted: {stats['entities_count']}")
    logger.info(f"  Cross-references: {stats['cross_refs_count']}")
    logger.info(f"  FAISS chunks: {stats['faiss_chunks']}")
    logger.info(f"  Graph nodes: {stats['graph_nodes']}")
    logger.info(f"  Graph edges: {stats['graph_edges']}")
    logger.info(f"  Total time: {total_time}s")
    logger.info(f"  Validation: {'PASS ✓' if validation['passed'] else 'FAIL ✗'}")

    if not validation["passed"]:
        for issue in validation.get("issues", []):
            logger.warning(f"  ⚠ {issue}")

    return stats


def _validate(
    sections_count: int,
    faiss_chunks: int,
    graph_nodes: int,
    graph_section_nodes: int,
    metadata_db: str,
    act_id: str = None,
) -> dict:
    """
    Validate consistency across data stores.

    Checks:
    - FAISS chunks >= sections (each section produces 1+ chunks)
    - Graph section nodes == sections
    - SQLite metadata rows == FAISS chunks
    """
    issues = []

    # Check: FAISS should have at least as many chunks as sections
    if faiss_chunks < sections_count:
        issues.append(
            f"FAISS chunks ({faiss_chunks}) < sections ({sections_count}) — data loss"
        )

    # Check: Graph section nodes should match extracted sections
    if graph_section_nodes != sections_count:
        issues.append(
            f"Graph section nodes ({graph_section_nodes}) != "
            f"extracted sections ({sections_count})"
        )

    # Check: SQLite metadata should match FAISS count
    try:
        conn = sqlite3.connect(metadata_db)
        sqlite_count = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        conn.close()

        if sqlite_count != faiss_chunks:
            issues.append(
                f"SQLite chunks ({sqlite_count}) != FAISS chunks ({faiss_chunks})"
            )
    except Exception as e:
        issues.append(f"SQLite validation failed: {e}")

    # Check: PostgreSQL section count should match extracted sections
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
        "faiss_chunks": faiss_chunks,
        "graph_nodes": graph_nodes,
        "graph_section_nodes": graph_section_nodes,
    }


def main():
    parser = argparse.ArgumentParser(
        description="LegAI Ingestion Pipeline — Ingest legislation into vector + graph stores"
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
        help="Skip PostgreSQL write (run without database)"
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
    )

    # Save stats to JSON
    stats_path = Path(args.data_dir) / f"{args.act_id}_ingestion_stats.json"
    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)
    logger.info(f"Stats saved to {stats_path}")


if __name__ == "__main__":
    main()
