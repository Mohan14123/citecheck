"""
Hierarchical Chunker for Legislative Intelligence Platform (CHG-001 + CHG-002).

Chunks legal sections by their structural hierarchy instead of fixed token sizes.
Each chunk preserves the full legal structure boundary and carries rich metadata.

Hierarchy: Act → Chapter → Part → Section → Subsection

Key design decisions:
  - Sections are the PRIMARY chunk unit (a section is a single legal statement).
  - Long sections (>2000 chars) are split at sub-section boundaries: (1), (2), etc.
  - Each chunk carries full provenance metadata (act, chapter, part, section, year).
  - chunk_id format: chk_{act_id}_{section_number}_{sub_index}

Usage:
    from ingestion.hierarchical_chunker import hierarchical_chunk, LegalChunk
    chunks = hierarchical_chunk(sections, act_id, act_name, year)
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# Try to import SectionData
try:
    from ingestion.extract_hierarchy import SectionData
except ImportError:
    from extract_hierarchy import SectionData


# Maximum characters per chunk before splitting at sub-section boundaries
MAX_CHUNK_CHARS = 2000

# Regex for sub-section boundaries: (1), (2), (3), etc.
SUBSECTION_SPLIT = re.compile(r"\n\s*\((\d+)\)\s+")


@dataclass
class LegalChunk:
    """A single chunk of legal text with full provenance metadata (CHG-002)."""

    # Identity
    chunk_id: str  # chk_{act_id}_{section_number}_{sub_index}
    section_id: str  # Reference back to SectionData.id

    # Content
    text: str  # The chunk text
    text_length: int = 0  # Character count

    # Structural metadata (CHG-002)
    act_id: str = ""
    act_name: str = ""
    year: int = 0
    section_number: str = ""
    section_title: str = ""
    chapter: Optional[str] = None
    part: Optional[str] = None
    parent_context: Optional[str] = None  # Parent chapter/part label

    # Chunk position
    sub_index: int = 0  # Position within the section (0 = first/only chunk)
    total_sub_chunks: int = 1  # How many chunks this section was split into

    # Provenance (CHG-014 placeholder)
    jurisdiction: str = "India"
    document_type: str = "Central Act"

    def to_payload(self) -> dict:
        """Convert to Qdrant-compatible payload dict."""
        return {
            "chunk_id": self.chunk_id,
            "section_id": self.section_id,
            "act_id": self.act_id,
            "act_name": self.act_name,
            "year": self.year,
            "section_number": self.section_number,
            "section_title": self.section_title,
            "chapter": self.chapter or "",
            "part": self.part or "",
            "parent_context": self.parent_context or "",
            "sub_index": self.sub_index,
            "total_sub_chunks": self.total_sub_chunks,
            "text_length": self.text_length,
            "jurisdiction": self.jurisdiction,
            "document_type": self.document_type,
            "text": self.text,
        }


def _generate_chunk_id(act_id: str, section_number: str, sub_index: int = 0) -> str:
    """Generate a deterministic chunk ID."""
    safe_num = section_number.replace(".", "_").replace(" ", "_").replace("-", "_")
    return f"chk_{act_id}_{safe_num}_{sub_index}"


def _split_at_subsections(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """
    Split a long section at sub-section boundaries: (1), (2), (3), etc.

    If the text is short enough, returns a single-element list.
    If no sub-section boundaries exist, falls back to paragraph splitting.
    """
    if len(text) <= max_chars:
        return [text]

    # Find sub-section boundary positions
    boundaries = list(SUBSECTION_SPLIT.finditer(text))

    if not boundaries:
        # No sub-section markers — fall back to paragraph-level splitting
        return _split_at_paragraphs(text, max_chars)

    # Split at sub-section boundaries, keeping chunks under max_chars
    chunks = []
    current_start = 0

    for i, match in enumerate(boundaries):
        # Don't split at the first boundary if it's near the start
        if match.start() - current_start < 100 and i == 0:
            continue

        # If adding the next sub-section would exceed max_chars, cut here
        if match.start() - current_start > max_chars:
            chunk_text = text[current_start : match.start()].strip()
            if chunk_text:
                chunks.append(chunk_text)
            current_start = match.start()

    # Don't forget the last chunk
    remaining = text[current_start:].strip()
    if remaining:
        chunks.append(remaining)

    # If we ended up with no splits, return the whole text
    if not chunks:
        return [text]

    return chunks


def _split_at_paragraphs(text: str, max_chars: int) -> list[str]:
    """Fallback splitter: split at double-newlines."""
    paragraphs = re.split(r"\n\s*\n", text)

    chunks = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 > max_chars and current:
            chunks.append(current.strip())
            current = para
        else:
            current = current + "\n\n" + para if current else para

    if current.strip():
        chunks.append(current.strip())

    return chunks if chunks else [text]


def hierarchical_chunk(
    sections: list[SectionData],
    act_id: str,
    act_name: str,
    year: int,
    max_chunk_chars: int = MAX_CHUNK_CHARS,
) -> list[LegalChunk]:
    """
    Convert SectionData objects into LegalChunks with hierarchical boundaries.

    Each section becomes 1 or more chunks. Long sections are split at
    sub-section boundaries (1), (2), (3). Short sections remain as a
    single chunk. Every chunk carries full structural metadata.

    Args:
        sections: List of SectionData from extract_hierarchy.
        act_id: Act identifier slug.
        act_name: Human-readable Act name.
        year: Year of the Act.
        max_chunk_chars: Maximum characters before splitting a section.

    Returns:
        List of LegalChunk objects ready for embedding and Qdrant ingestion.
    """
    if not sections:
        logger.warning("No sections provided for chunking.")
        return []

    logger.info(
        f"Hierarchical chunking: {len(sections)} sections from {act_name} ({year}), "
        f"max_chunk_chars={max_chunk_chars}"
    )

    all_chunks: list[LegalChunk] = []
    split_count = 0

    for section in sections:
        # Split the section if it's too long
        text_parts = _split_at_subsections(section.full_text, max_chunk_chars)
        total_parts = len(text_parts)

        if total_parts > 1:
            split_count += 1

        for sub_idx, text_part in enumerate(text_parts):
            chunk = LegalChunk(
                chunk_id=_generate_chunk_id(act_id, section.number, sub_idx),
                section_id=section.id,
                text=text_part,
                text_length=len(text_part),
                act_id=act_id,
                act_name=act_name,
                year=year,
                section_number=section.number,
                section_title=section.title,
                chapter=section.chapter,
                part=section.part,
                parent_context=section.parent_id,
                sub_index=sub_idx,
                total_sub_chunks=total_parts,
            )
            all_chunks.append(chunk)

    # Stats
    avg_len = sum(c.text_length for c in all_chunks) / max(len(all_chunks), 1)
    logger.info(
        f"Chunking complete: {len(sections)} sections → {len(all_chunks)} chunks "
        f"({split_count} sections were split, avg chunk length: {avg_len:.0f} chars)"
    )

    return all_chunks


if __name__ == "__main__":
    import sys
    from pathlib import Path

    if len(sys.argv) < 3:
        print(
            "Usage: python hierarchical_chunker.py <text_file> <act_id> [act_name] [year]"
        )
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)

    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    act_id = sys.argv[2]
    act_name = sys.argv[3] if len(sys.argv) > 3 else act_id
    year = int(sys.argv[4]) if len(sys.argv) > 4 else 2024

    from ingestion.extract_hierarchy import extract_hierarchy

    sections = extract_hierarchy(text, act_id, act_name, year)

    chunks = hierarchical_chunk(sections, act_id, act_name, year)

    print(f"\n--- {len(chunks)} chunks from {len(sections)} sections ---\n")
    for c in chunks[:15]:
        print(f"  [{c.chunk_id}] §{c.section_number}: {c.section_title[:50]}")
        print(f"    Chapter: {c.chapter} | Part: {c.part}")
        print(
            f"    Sub-chunk: {c.sub_index + 1}/{c.total_sub_chunks} | Length: {c.text_length} chars"
        )
        print()

    # Distribution stats
    lengths = [c.text_length for c in chunks]
    print(f"  Min length: {min(lengths)} chars")
    print(f"  Max length: {max(lengths)} chars")
    print(f"  Avg length: {sum(lengths) / len(lengths):.0f} chars")
    print(
        f"  Sections split: {sum(1 for c in chunks if c.total_sub_chunks > 1 and c.sub_index == 0)}"
    )
