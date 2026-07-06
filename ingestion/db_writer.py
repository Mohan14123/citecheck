"""
Database Writer for Ingestion Pipeline.

Writes parsed Act and Section data into PostgreSQL using SQLAlchemy ORM.
Called by run_ingestion.py after entity extraction and before FAISS/graph builds.

Usage:
    from ingestion.db_writer import write_to_postgres
    counts = write_to_postgres(sections, act_id, act_name, year)
"""

import logging
import sys
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session
from backend.app.database import SessionLocal
from backend.app.models.db_models import Act, Section

logger = logging.getLogger(__name__)

# Try to import SectionData
try:
    from ingestion.extract_hierarchy import SectionData
except ImportError:
    from extract_hierarchy import SectionData


def write_to_postgres(
    sections: list[SectionData],
    act_id: str,
    act_name: str,
    year: int,
    ministry: str = None,
    source_url: str = None,
) -> dict:
    """
    Write Act and Section records to PostgreSQL.

    Creates or updates the Act record, then bulk-inserts all Section records
    in a single transaction. Uses INSERT ... ON CONFLICT DO UPDATE to handle
    re-ingestion of the same Act (idempotent).

    Args:
        sections: List of SectionData from extract_hierarchy.
        act_id: Act identifier slug.
        act_name: Human-readable Act name.
        year: Year of the Act.
        ministry: Responsible ministry (optional).
        source_url: Source document URL (optional).

    Returns:
        Dict with insert counts: act_created, sections_inserted, sections_updated.
    """
    if not sections:
        logger.warning("No sections to write to PostgreSQL.")
        return {"act_created": False, "sections_inserted": 0, "sections_updated": 0}

    db: Session = SessionLocal()
    stats = {"act_created": False, "sections_inserted": 0, "sections_updated": 0}

    try:
        # --- Upsert Act ---
        existing_act = db.query(Act).filter(Act.id == act_id).first()
        if existing_act:
            existing_act.name = act_name
            existing_act.year = year
            if ministry:
                existing_act.ministry = ministry
            if source_url:
                existing_act.source_url = source_url
            logger.info(f"Updated existing Act: {act_id}")
        else:
            act = Act(
                id=act_id,
                name=act_name,
                year=year,
                ministry=ministry,
                status="active",
                source_url=source_url,
            )
            db.add(act)
            stats["act_created"] = True
            logger.info(f"Created new Act: {act_id}")

        # Flush to ensure Act FK is available
        db.flush()

        # --- Upsert Sections ---
        existing_section_ids = set(
            row[0]
            for row in db.query(Section.id).filter(Section.act_id == act_id).all()
        )

        for section_data in sections:
            if section_data.id in existing_section_ids:
                # Update existing section
                db.query(Section).filter(Section.id == section_data.id).update(
                    {
                        "number": section_data.number,
                        "title": section_data.title,
                        "full_text": section_data.full_text,
                        "chapter": section_data.chapter,
                        "part": section_data.part,
                        "parent_id": None,  # parent_id is chapter context, not a section FK
                    }
                )
                stats["sections_updated"] += 1
            else:
                # Insert new section
                section = Section(
                    id=section_data.id,
                    act_id=act_id,
                    parent_id=None,  # parent_id is chapter context string, not a section FK
                    number=section_data.number,
                    title=section_data.title,
                    full_text=section_data.full_text,
                    chapter=section_data.chapter,
                    part=section_data.part,
                    status="active",
                )
                db.add(section)
                stats["sections_inserted"] += 1

        # Commit entire transaction
        db.commit()

        total = stats["sections_inserted"] + stats["sections_updated"]
        logger.info(
            f"PostgreSQL write complete: {stats['sections_inserted']} inserted, "
            f"{stats['sections_updated']} updated ({total} total sections)"
        )

    except Exception as e:
        db.rollback()
        logger.error(f"PostgreSQL write failed, rolled back: {e}")
        raise
    finally:
        db.close()

    return stats


def get_postgres_counts(act_id: str) -> dict:
    """
    Get current row counts from PostgreSQL for validation.

    Returns:
        Dict with act_exists, section_count.
    """
    db: Session = SessionLocal()
    try:
        act_exists = db.query(Act).filter(Act.id == act_id).first() is not None
        section_count = db.query(Section).filter(Section.act_id == act_id).count()
        return {"act_exists": act_exists, "section_count": section_count}
    finally:
        db.close()
