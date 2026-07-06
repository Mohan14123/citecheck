"""
Entity Extractor for Legislative Intelligence Platform.

Uses SpaCy with custom EntityRuler patterns to extract legal entities
from Indian legislative text: obligations, penalties, authorities,
and cross-references.

The custom EntityRuler runs BEFORE SpaCy's built-in NER, so our
rule-based patterns take priority. SpaCy's statistical NER still
catches entities we didn't write explicit rules for (dates, money, orgs).

Usage:
    from ingestion.extract_entities import extract_entities, LegalEntity
    entities = extract_entities(sections, nlp=None)
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional

import spacy
from spacy.language import Language

logger = logging.getLogger(__name__)

# Try to import SectionData — handle both standalone and module usage
try:
    from ingestion.extract_hierarchy import SectionData
except ImportError:
    from extract_hierarchy import SectionData


@dataclass
class LegalEntity:
    """Represents an extracted legal entity from a section."""

    text: str  # The matched text span
    label: str  # OBLIGATION | PENALTY | AUTHORITY | CROSS_REF
    section_id: str  # ID of the section this entity was found in
    start_char: int  # Character offset start within section text
    end_char: int  # Character offset end within section text


# --- Custom Legal Patterns for EntityRuler ---

LEGAL_PATTERNS = [
    # === CROSS-REFERENCES ===
    # "Section 185 of the Companies Act"
    {
        "label": "CROSS_REF",
        "pattern": [
            {"LOWER": {"IN": ["section", "sections"]}},
            {"SHAPE": {"IN": ["ddd", "dd", "d", "ddA", "dddA"]}},
            {"LOWER": "of"},
            {"LOWER": "the", "OP": "?"},
            {"IS_TITLE": True, "OP": "+"},
            {"LOWER": "act"},
        ],
    },
    # "section 185"
    {
        "label": "CROSS_REF",
        "pattern": [
            {"LOWER": {"IN": ["section", "sub-section"]}},
            {"TEXT": {"REGEX": r"^\d+[A-Z]?$"}},
        ],
    },
    # "under this Act"
    {
        "label": "CROSS_REF",
        "pattern": [
            {"LOWER": "under"},
            {"LOWER": "this"},
            {"LOWER": "act"},
        ],
    },
    # "referred to in section X"
    {
        "label": "CROSS_REF",
        "pattern": [
            {"LOWER": "referred"},
            {"LOWER": "to"},
            {"LOWER": "in"},
            {"LOWER": "section"},
            {"TEXT": {"REGEX": r"^\d+[A-Z]?$"}},
        ],
    },
    # "clause (a) of section X"
    {
        "label": "CROSS_REF",
        "pattern": [
            {"LOWER": "clause"},
            {"TEXT": "("},
            {"IS_ALPHA": True},
            {"TEXT": ")"},
            {"LOWER": "of"},
            {"LOWER": "section"},
            {"TEXT": {"REGEX": r"^\d+[A-Z]?$"}},
        ],
    },
    # === PENALTIES ===
    # "punishable with fine"
    {
        "label": "PENALTY",
        "pattern": [
            {"LOWER": "punishable"},
            {"LOWER": "with"},
            {"LOWER": {"IN": ["fine", "imprisonment"]}},
        ],
    },
    # "shall be liable to a penalty"
    {
        "label": "PENALTY",
        "pattern": [
            {"LOWER": "liable"},
            {"LOWER": "to"},
            {"LOWER": {"IN": ["a", "the"]}, "OP": "?"},
            {"LOWER": {"IN": ["penalty", "fine", "punishment"]}},
        ],
    },
    # "not exceeding X rupees"
    {
        "label": "PENALTY",
        "pattern": [
            {"LOWER": "not"},
            {"LOWER": {"IN": ["exceeding", "less"]}},
            {"LOWER": "than", "OP": "?"},
            {"IS_DIGIT": True, "OP": "+"},
            {"LOWER": {"IN": ["rupees", "lakh", "crore"]}, "OP": "?"},
        ],
    },
    # "imprisonment for a term"
    {
        "label": "PENALTY",
        "pattern": [
            {"LOWER": "imprisonment"},
            {"LOWER": "for"},
            {"LOWER": "a"},
            {"LOWER": "term"},
        ],
    },
    # === AUTHORITIES ===
    {"label": "AUTHORITY", "pattern": [{"LOWER": "central"}, {"LOWER": "government"}]},
    {"label": "AUTHORITY", "pattern": [{"LOWER": "state"}, {"LOWER": "government"}]},
    {
        "label": "AUTHORITY",
        "pattern": [{"LOWER": "registrar"}, {"LOWER": "of"}, {"LOWER": "companies"}],
    },
    {"label": "AUTHORITY", "pattern": [{"LOWER": "registrar"}]},
    {"label": "AUTHORITY", "pattern": [{"LOWER": "tribunal"}]},
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "securities"},
            {"LOWER": "and"},
            {"LOWER": "exchange"},
            {"LOWER": "board"},
        ],
    },
    {"label": "AUTHORITY", "pattern": [{"LOWER": "sebi"}]},
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "reserve"},
            {"LOWER": "bank"},
            {"LOWER": "of"},
            {"LOWER": "india"},
        ],
    },
    {"label": "AUTHORITY", "pattern": [{"TEXT": "RBI"}]},
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "national"},
            {"LOWER": "company"},
            {"LOWER": "law"},
            {"LOWER": "tribunal"},
        ],
    },
    {"label": "AUTHORITY", "pattern": [{"TEXT": "NCLT"}]},
    {"label": "AUTHORITY", "pattern": [{"TEXT": "NCLAT"}]},
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "company"},
            {"LOWER": "liquidator"},
        ],
    },
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "official"},
            {"LOWER": "liquidator"},
        ],
    },
    {
        "label": "AUTHORITY",
        "pattern": [
            {"LOWER": "serious"},
            {"LOWER": "fraud"},
            {"LOWER": "investigation"},
            {"LOWER": "office"},
        ],
    },
    {"label": "AUTHORITY", "pattern": [{"TEXT": "SFIO"}]},
    # === OBLIGATIONS ===
    # "shall" obligations — the core obligation marker in Indian law
    {
        "label": "OBLIGATION",
        "pattern": [
            {
                "LOWER": {
                    "IN": [
                        "company",
                        "director",
                        "person",
                        "board",
                        "auditor",
                        "member",
                    ]
                },
                "OP": "?",
            },
            {"LOWER": "shall"},
            {"LOWER": "not", "OP": "?"},
        ],
    },
    # "is required to"
    {
        "label": "OBLIGATION",
        "pattern": [
            {"LOWER": "is"},
            {"LOWER": "required"},
            {"LOWER": "to"},
        ],
    },
    # "every company shall"
    {
        "label": "OBLIGATION",
        "pattern": [
            {"LOWER": "every"},
            {"LOWER": {"IN": ["company", "director", "person", "auditor"]}},
            {"LOWER": "shall"},
        ],
    },
    # "it shall be the duty"
    {
        "label": "OBLIGATION",
        "pattern": [
            {"LOWER": "shall"},
            {"LOWER": "be"},
            {"LOWER": "the"},
            {"LOWER": "duty"},
        ],
    },
    # "no company shall" (prohibition — a type of obligation)
    {
        "label": "OBLIGATION",
        "pattern": [
            {"LOWER": "no"},
            {"LOWER": {"IN": ["company", "director", "person", "auditor"]}},
            {"LOWER": "shall"},
        ],
    },
]


def _load_nlp() -> Language:
    """Load SpaCy model with custom EntityRuler for legal text."""
    logger.info("Loading SpaCy en_core_web_md model...")
    nlp = spacy.load("en_core_web_md")

    # Add EntityRuler BEFORE built-in NER — our rules take priority
    ruler = nlp.add_pipe("entity_ruler", before="ner")
    ruler.add_patterns(LEGAL_PATTERNS)

    logger.info(
        f"Loaded SpaCy pipeline with {len(LEGAL_PATTERNS)} custom legal patterns. "
        f"Pipeline components: {nlp.pipe_names}"
    )

    return nlp


def extract_entities(
    sections: list[SectionData],
    nlp: Optional[Language] = None,
    batch_size: int = 50,
) -> list[LegalEntity]:
    """
    Extract legal entities from a list of sections using SpaCy + EntityRuler.

    EntityRuler runs BEFORE SpaCy's NER, so our custom patterns (OBLIGATION,
    PENALTY, AUTHORITY, CROSS_REF) take priority over statistical predictions.
    SpaCy's NER still catches standard entities (DATE, MONEY, ORG) that we
    didn't write rules for.

    Args:
        sections: List of SectionData from extract_hierarchy.
        nlp: Pre-loaded SpaCy model (optional — loaded automatically if None).
        batch_size: Number of sections to process in each SpaCy batch.

    Returns:
        List of LegalEntity objects with section_id references.
    """
    if not sections:
        logger.warning("No sections provided for entity extraction.")
        return []

    if nlp is None:
        nlp = _load_nlp()

    logger.info(f"Extracting entities from {len(sections)} sections...")

    all_entities: list[LegalEntity] = []

    # Process in batches for memory efficiency
    for batch_start in range(0, len(sections), batch_size):
        batch = sections[batch_start : batch_start + batch_size]
        texts = [s.full_text for s in batch]

        # Use nlp.pipe for efficient batch processing
        for doc, section in zip(nlp.pipe(texts, batch_size=batch_size), batch):
            for ent in doc.ents:
                # Only keep our custom labels + useful built-in ones
                if ent.label_ in (
                    "OBLIGATION",
                    "PENALTY",
                    "AUTHORITY",
                    "CROSS_REF",
                    "DATE",
                    "MONEY",
                    "ORG",
                    "LAW",
                ):
                    entity = LegalEntity(
                        text=ent.text,
                        label=ent.label_,
                        section_id=section.id,
                        start_char=ent.start_char,
                        end_char=ent.end_char,
                    )
                    all_entities.append(entity)

        logger.info(
            f"  Processed {min(batch_start + batch_size, len(sections))}/{len(sections)} sections "
            f"({len(all_entities)} entities so far)"
        )

    # Log summary by label
    label_counts: dict[str, int] = {}
    for e in all_entities:
        label_counts[e.label] = label_counts.get(e.label, 0) + 1

    logger.info(f"Entity extraction complete. Total: {len(all_entities)}")
    for label, count in sorted(label_counts.items()):
        logger.info(f"  {label}: {count}")

    return all_entities


def extract_cross_references_regex(
    sections: list[SectionData],
) -> list[dict]:
    """
    Fast regex-based cross-reference extraction (no SpaCy needed).

    Extracts "Section X of the Y Act" patterns for building graph edges.
    This is faster than full SpaCy processing and can be used independently.

    Returns:
        List of dicts with source_section_id, target_section_number,
        target_act_name.
    """
    cross_ref_pattern = re.compile(
        r"[Ss]ection\s+(\d+[A-Z]?)\s+of\s+(?:the\s+)?(.+?Act(?:,?\s+\d{4})?)",
        re.IGNORECASE,
    )
    self_ref_pattern = re.compile(
        r"[Ss]ection\s+(\d+[A-Z]?)",
        re.IGNORECASE,
    )

    refs = []
    for section in sections:
        # External cross-references
        for match in cross_ref_pattern.finditer(section.full_text):
            refs.append(
                {
                    "source_section_id": section.id,
                    "target_section_number": match.group(1),
                    "target_act_name": match.group(2).strip(),
                    "type": "external",
                }
            )

        # Internal self-references (section X of this Act)
        for match in self_ref_pattern.finditer(section.full_text):
            target_num = match.group(1)
            if target_num != section.number:  # Don't self-reference
                refs.append(
                    {
                        "source_section_id": section.id,
                        "target_section_number": target_num,
                        "target_act_name": section.act_id,
                        "type": "internal",
                    }
                )

    logger.info(f"Regex cross-reference extraction: {len(refs)} references found")
    return refs


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python extract_entities.py <text_file> <act_id>")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)

    from pathlib import Path

    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    act_id = sys.argv[2]

    # First extract hierarchy
    try:
        from ingestion.extract_hierarchy import extract_hierarchy
    except ImportError:
        from extract_hierarchy import extract_hierarchy

    sections = extract_hierarchy(text, act_id)
    print(f"\nExtracted {len(sections)} sections, running entity extraction...\n")

    # Run entity extraction
    entities = extract_entities(sections)

    # Print sample entities
    print("\n--- Sample entities (first 30) ---\n")
    for e in entities[:30]:
        print(f"  [{e.label:12s}] {e.text[:60]:60s}  (in {e.section_id})")

    # Also run fast regex cross-reference extraction
    print("\n--- Cross-references (regex) ---\n")
    refs = extract_cross_references_regex(sections)
    for r in refs[:20]:
        print(
            f"  {r['source_section_id']} -> Section {r['target_section_number']} of {r['target_act_name']}"
        )
