"""
Amendments Router for Legislative Intelligence Platform.

GET /v1/amendments/:id — Returns the amendment history of a section.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.app.database import get_db
from backend.app.models.db_models import Amendment
from backend.app.models.schemas import AmendmentResponse

router = APIRouter()

@router.get("/{section_id}", response_model=List[AmendmentResponse])
def get_amendments(section_id: str, db: Session = Depends(get_db)):
    """
    Get the temporal amendment history for a specific section.
    Queries the PostgreSQL database (and conceptually Neo4j for deep graph references).
    """
    amendments = db.query(Amendment).filter(Amendment.target_section_id == section_id).all()
    if not amendments:
        return []
    return amendments
