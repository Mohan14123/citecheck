"""
Hierarchy Extractor for Legislative Intelligence Platform.

Parses raw text from PDF/Markdown parsers and extracts the structural
hierarchy of an Indian Act: Chapters, Parts, Sections, Sub-sections.

Produces a flat list of SectionData objects with parent-child relationships
encoded via parent_id fields.

The key challenge is distinguishing actual legislative sections from
footnotes/amendment notes that use similar numbering (e.g., "1. Subs. by Act...").

Usage:
    from ingestion.extract_hierarchy import extract_hierarchy, SectionData
    sections = extract_hierarchy(raw_text, act_id="companies_act_2013")
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class SectionData:
    """Represents a parsed section of an Act."""
    id: str                         # e.g., sec_companies_act_2013_185_0
    act_id: str                     # e.g., companies_act_2013
    number: str                     # e.g., "185", "10A", "378ZA"
    title: str                      # e.g., "Loan to directors, etc."
    full_text: str                  # complete section body text
    parent_id: Optional[str] = None # chapter/part parent reference
    chapter: Optional[str] = None   # e.g., "CHAPTER XII"
    part: Optional[str] = None      # e.g., "PART I"
    chunk_index: int = 0            # for sections split into chunks


def _generate_section_id(act_id: str, section_number: str, chunk_index: int = 0) -> str:
    """
    Generate a deterministic section ID.

    Format: sec_{act_slug}_{section_number}_{chunk_index}
    Examples:
        sec_companies_act_2013_185_0
        sec_it_act_2000_43A_0
    """
    safe_number = section_number.replace(".", "_").replace(" ", "_").replace("-", "_")
    return f"sec_{act_id}_{safe_number}_{chunk_index}"


# --- Regex patterns for Indian legislative text structure ---

# Chapter: "CHAPTER I", "CHAPTER XII", "CHAPTER XXIA"
CHAPTER_PATTERN = re.compile(
    r"^\s*CHAPTER\s+([IVXLCDM]+[A-Z]?)\s*$",
    re.MULTILINE
)

# Part: "PART I", "PART II.—Private placement"
PART_PATTERN = re.compile(
    r"^\s*PART\s+([IVXLCDM]+)\s*[.—\-]?\s*(.*)$",
    re.MULTILINE
)

# Chapter title line (all caps, follows a CHAPTER marker)
CHAPTER_TITLE_PATTERN = re.compile(r"^[A-Z][A-Z\s,]+$")

# Section heading — the core pattern for Indian legislation body text.
# Matches patterns like:
#   "185. Loan to directors, etc.—(1) ..."
#   "10A. Commencement of business, etc.—..."
#   "1. Short title, extent, commencement and application. **—** (1) ..."
#   "**48. Variations of shareholders' rights.** —(1) ..."
#   "378ZA. Annual general meetings.—..."
#
# Key: real sections have a title followed by an em-dash (— or **—**) and body text.
# Footnotes like "1. Subs. by Act..." do NOT have this em-dash pattern.
SECTION_WITH_DASH_PATTERN = re.compile(
    r"^(?:\*\*)?(\d+[A-Z]?(?:\s*-\s*[A-Z])?)\.\s+"  # section number: "185.", "10A."
    r"(.+?)"                                           # title text
    r"(?:\.\s*\*\*\s*)?[—–]\s*"                       # em-dash (with optional bold markers)
    r"(.*)$",                                          # body start
    re.MULTILINE
)

# Footnote/amendment note patterns to EXCLUDE
FOOTNOTE_PATTERNS = [
    re.compile(r"^\d+\.\s+(?:Subs\.|Ins\.|The\s+(?:Explanation|Proviso|word|words))", re.IGNORECASE),
    re.compile(r"^\d+\.\s+Clause\s*\(", re.IGNORECASE),
    re.compile(r"^\d+\.\s+(?:Omitted|Repealed)\s+by", re.IGNORECASE),
    re.compile(r"^\d+\.\s+(?:w\.e\.f\.|vide\s+notification)", re.IGNORECASE),
    re.compile(r"^\d+\.\s+(?:Added|Numbered)\s+by\s+Act", re.IGNORECASE),
]


def _is_footnote(text: str) -> bool:
    """Check if a line looks like a footnote/amendment annotation rather than a real section."""
    for pattern in FOOTNOTE_PATTERNS:
        if pattern.match(text.strip()):
            return True
    return False


def _find_body_start(text: str) -> int:
    """
    Find where the actual body of the Act begins (after table of contents).

    Looks for "BE it enacted by Parliament" or similar markers.
    """
    markers = [
        "BE it enacted by Parliament",
        "An Act to",
        "CHAPTER I\nPRELIMINARY",
    ]
    for marker in markers:
        pos = text.find(marker)
        if pos != -1:
            return pos

    return 0


def _extract_chapter_title(text: str, chapter_end: int, next_start: int) -> str:
    """Extract the title line that typically follows a CHAPTER marker."""
    region = text[chapter_end:min(chapter_end + 300, next_start)]
    lines = [line_str.strip() for line_str in region.split("\n") if line_str.strip()]
    for line in lines[:3]:
        if CHAPTER_TITLE_PATTERN.match(line) and len(line) > 3:
            return line
    return ""


def extract_hierarchy(
    raw_text: str,
    act_id: str,
    act_name: Optional[str] = None,
    year: Optional[int] = None,
) -> list[SectionData]:
    """
    Extract structural hierarchy from raw legislative text.

    Uses the em-dash pattern (—) to reliably distinguish real section
    headings from numbered footnotes. Real sections in Indian legislation
    follow the format: "N. Title.—Body text" or "N. Title. **—** Body text".

    Args:
        raw_text: Raw text from parse_pdf or parse_markdown.
        act_id: Identifier slug for the Act (e.g., "companies_act_2013").
        act_name: Human-readable Act name (optional).
        year: Year of the Act (optional).

    Returns:
        List of SectionData objects representing all extracted sections.
    """
    if not raw_text:
        logger.error("Empty text provided to hierarchy extractor.")
        return []

    logger.info(f"Extracting hierarchy for act: {act_id}")

    # Find where the actual legislative body starts (skip table of contents)
    body_start = _find_body_start(raw_text)
    body_text = raw_text[body_start:]

    # --- Pass 1: Find all structural markers (chapters, parts) ---
    chapters = []
    for match in CHAPTER_PATTERN.finditer(body_text):
        chapters.append({
            "number": match.group(1),
            "start": match.start() + body_start,
            "end": match.end() + body_start,
        })

    parts = []
    for match in PART_PATTERN.finditer(body_text):
        parts.append({
            "number": match.group(1),
            "title": match.group(2).strip() if match.group(2) else "",
            "start": match.start() + body_start,
        })

    logger.info(f"Found {len(chapters)} chapters, {len(parts)} parts")

    # --- Pass 2: Find all real section headings using the em-dash pattern ---
    section_matches = []
    for match in SECTION_WITH_DASH_PATTERN.finditer(body_text):
        full_line = match.group(0)

        # Skip footnotes that somehow have an em-dash
        if _is_footnote(full_line):
            continue

        section_num = match.group(1).strip().strip("*")
        title = match.group(2).strip().rstrip(".").strip("*").strip()
        # match.group(3) is the body start text, but it is currently unused here

        # Skip if title is very short or looks like a footnote reference
        if len(title) < 3:
            continue

        # Skip omitted sections
        if "[Omitted" in title:
            continue

        section_matches.append({
            "number": section_num,
            "title": title,
            "abs_start": match.start() + body_start,
            "abs_end": match.end() + body_start,
        })

    logger.info(f"Found {len(section_matches)} section headings with em-dash pattern")

    # --- Pass 3: Extract section bodies and assign parent context ---
    sections: list[SectionData] = []
    seen_ids: dict[str, int] = {}  # Track duplicate IDs

    for i, sec in enumerate(section_matches):
        # Determine end of this section's body (start of next section)
        if i + 1 < len(section_matches):
            body_end = section_matches[i + 1]["abs_start"]
        else:
            body_end = len(raw_text)

        full_text = raw_text[sec["abs_start"]:body_end].strip()

        # Skip very short sections (likely noise)
        if len(full_text) < 30:
            continue

        # Determine parent chapter/part
        current_chapter = None
        current_chapter_title = None
        for ch in chapters:
            if ch["start"] <= sec["abs_start"]:
                current_chapter = f"CHAPTER {ch['number']}"
                # Try to find chapter title
                next_pos = sec["abs_start"]
                for next_ch in chapters:
                    if next_ch["start"] > ch["start"]:
                        next_pos = min(next_pos, next_ch["start"])
                        break
                current_chapter_title = _extract_chapter_title(
                    raw_text, ch["end"], next_pos
                )
            else:
                break

        current_part = None
        for pt in parts:
            if pt["start"] <= sec["abs_start"]:
                current_part = f"PART {pt['number']}"
                if pt["title"]:
                    current_part += f" — {pt['title']}"
            else:
                break

        # Generate unique section ID
        base_id = _generate_section_id(act_id, sec["number"])
        if base_id in seen_ids:
            seen_ids[base_id] += 1
            section_id = f"{base_id}_{seen_ids[base_id]}"
        else:
            seen_ids[base_id] = 0
            section_id = base_id

        parent_ref = current_chapter
        if current_chapter_title:
            parent_ref = f"{current_chapter} — {current_chapter_title}"

        section = SectionData(
            id=section_id,
            act_id=act_id,
            number=sec["number"],
            title=sec["title"],
            full_text=full_text,
            parent_id=parent_ref,
            chapter=current_chapter,
            part=current_part,
        )
        sections.append(section)

    logger.info(
        f"Extracted {len(sections)} sections from {act_id} "
        f"(skipped omitted sections and footnotes)"
    )

    return sections


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python extract_hierarchy.py <text_file> <act_id>")
        print("Example: python extract_hierarchy.py data/companies_act_2013.md companies_act_2013")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)

    from pathlib import Path
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    act_id = sys.argv[2]

    sections = extract_hierarchy(text, act_id)

    print(f"\n--- Extracted {len(sections)} sections ---\n")
    for s in sections[:25]:
        print(f"  [{s.id}] §{s.number}: {s.title[:70]}")
        print(f"    Chapter: {s.chapter} | Part: {s.part}")
        print(f"    Text length: {len(s.full_text)} chars")
        print()

    # Summary stats
    print("\n--- Summary ---")
    print(f"Total sections: {len(sections)}")
    unique_chapters = set(s.chapter for s in sections if s.chapter)
    print(f"Unique chapters: {len(unique_chapters)}")
    avg_len = sum(len(s.full_text) for s in sections) / max(len(sections), 1)
    print(f"Average section text length: {avg_len:.0f} chars")
