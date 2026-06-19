"""
SQLAlchemy ORM models for the Legislative Intelligence Platform.

Three core tables matching the schema defined in .agent/info.md:
  - Act: Top-level legislative instrument (Companies Act 2013, etc.)
  - Section: Individual numbered sections within an Act
  - Amendment: Change records linking amending acts to target sections

The Section model includes a tsvector column for PostgreSQL full-text search,
auto-updated via a database trigger on INSERT/UPDATE.
"""

from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    Column, String, Integer, Text, Date, DateTime,
    ForeignKey, Index, func, text as sa_text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import TSVECTOR

from backend.app.database import Base


class Act(Base):
    """
    Represents a legislative Act (e.g., Companies Act 2013).

    Primary key is a slug identifier (e.g., 'companies_act_2013') matching
    the act_id used throughout the ingestion pipeline.
    """
    __tablename__ = "acts"

    id = Column(String(128), primary_key=True)
    name = Column(Text, nullable=False)
    year = Column(Integer, nullable=True)
    ministry = Column(Text, nullable=True)
    status = Column(String(32), default="active", nullable=False)
    source_url = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    sections = relationship("Section", back_populates="act", cascade="all, delete-orphan")
    amending_amendments = relationship(
        "Amendment",
        foreign_keys="Amendment.amending_act_id",
        back_populates="amending_act",
    )

    def __repr__(self) -> str:
        return f"<Act(id='{self.id}', name='{self.name}', year={self.year})>"


class Section(Base):
    """
    Represents a numbered section within an Act.

    Section IDs use the deterministic format: sec_{act_slug}_{section_number}_{chunk_index}
    These same IDs are used as FAISS chunk metadata keys and NetworkX node IDs,
    ensuring consistency across all three data stores.

    The search_vector column is a TSVector automatically updated by a
    PostgreSQL trigger on title + full_text changes.
    """
    __tablename__ = "sections"

    id = Column(String(128), primary_key=True)
    act_id = Column(String(128), ForeignKey("acts.id"), nullable=False, index=True)
    parent_id = Column(String(128), ForeignKey("sections.id"), nullable=True)
    number = Column(String(64), nullable=True)
    title = Column(Text, nullable=True)
    full_text = Column(Text, nullable=False)
    effective_date = Column(Date, nullable=True)
    status = Column(String(32), default="active", nullable=False)
    chapter = Column(Text, nullable=True)
    part = Column(Text, nullable=True)
    search_vector = Column(TSVECTOR, nullable=True)

    # Relationships
    act = relationship("Act", back_populates="sections")
    parent = relationship("Section", remote_side=[id], backref="children")
    target_amendments = relationship(
        "Amendment",
        foreign_keys="Amendment.target_section_id",
        back_populates="target_section",
    )

    __table_args__ = (
        Index("idx_sections_search_vector", "search_vector", postgresql_using="gin"),
        Index("idx_sections_act_id", "act_id"),
        Index("idx_sections_number", "number"),
    )

    def __repr__(self) -> str:
        return f"<Section(id='{self.id}', number='{self.number}', title='{self.title[:50] if self.title else ''}')>"


class Amendment(Base):
    """
    Represents an amendment to a section by another Act.

    Tracks the change_type (substitution, insertion, deletion, addition)
    along with the previous and amended text for diff views.
    """
    __tablename__ = "amendments"

    id = Column(String(128), primary_key=True)
    target_section_id = Column(
        String(128), ForeignKey("sections.id"), nullable=False, index=True
    )
    amending_act_id = Column(
        String(128), ForeignKey("acts.id"), nullable=True, index=True
    )
    change_type = Column(String(32), nullable=True)  # substitution|insertion|deletion|addition
    previous_text = Column(Text, nullable=True)
    amended_text = Column(Text, nullable=True)
    effective_date = Column(Date, nullable=True)

    # Relationships
    target_section = relationship(
        "Section",
        foreign_keys=[target_section_id],
        back_populates="target_amendments",
    )
    amending_act = relationship(
        "Act",
        foreign_keys=[amending_act_id],
        back_populates="amending_amendments",
    )

    def __repr__(self) -> str:
        return f"<Amendment(id='{self.id}', type='{self.change_type}', target='{self.target_section_id}')>"
