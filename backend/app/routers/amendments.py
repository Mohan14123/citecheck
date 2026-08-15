"""
Amendments Router for Legislative Intelligence Platform.

GET /v1/amendments/:id — Returns the amendment history of a section.
"""

import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List

from backend.app.database import get_db
from backend.app.models.db_models import Amendment
from backend.app.models.schemas import AmendmentResponse
from backend.app.retrieval.neo4j_amendments import get_neo4j_amendments_agent

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/{section_id}", response_model=List[AmendmentResponse])
def get_amendments(section_id: str, db: Session = Depends(get_db)):
    """
    Get the temporal amendment history for a specific section.
    Queries Neo4j for AMENDS edges first, then falls back to PostgreSQL.
    """
    # Try Neo4j first
    try:
        agent = get_neo4j_amendments_agent()
        neo4j_results = agent.get_amendments(section_id)
        if neo4j_results:
            logger.info(
                f"Found {len(neo4j_results)} amendments in Neo4j for {section_id}"
            )
            # Map Neo4j results to response schema
            response = []
            for r in neo4j_results:
                response.append(
                    AmendmentResponse(
                        id=f"amend_{section_id}_{r['amending_act_id']}",
                        target_section_id=section_id,
                        amending_act_id=r["amending_act_id"],
                        change_type=r["change_type"] or "modification",
                        previous_text=r["previous_text"],
                        amended_text=r["amended_text"],
                        effective_date=r["effective_date"],
                    )
                )
            return response
    except Exception as e:
        logger.error(f"Failed to fetch amendments from Neo4j: {e}")

    # Fallback to PostgreSQL
    logger.info(f"Falling back to PostgreSQL for amendments to {section_id}")
    amendments = (
        db.query(Amendment).filter(Amendment.target_section_id == section_id).all()
    )
    if not amendments:
        return []

    return [AmendmentResponse.model_validate(a) for a in amendments]
