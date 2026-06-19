"""
Markdown Parser for Legislative Intelligence Platform.

Secondary ingestion path — extracts clean text from pre-converted
Markdown files of Indian legislation. Strips Markdown formatting
artifacts and normalizes output to match parse_pdf output format.

Usage:
    from ingestion.parse_markdown import parse_markdown
    raw_text = parse_markdown("data/companies_act_2013.md")
"""

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def _strip_markdown_formatting(text: str) -> str:
    """
    Remove Markdown formatting artifacts while preserving structural
    markers (CHAPTER, PART, Section headings) that the hierarchy
    extractor depends on.
    """
    lines = text.splitlines()
    cleaned_lines = []
    in_code_block = False

    for line in lines:
        stripped = line.strip()

        # Track code fence blocks (``` ... ```)
        if stripped.startswith("```"):
            # Check if the code fence contains content on the same line
            content_after_fence = stripped[3:].strip()
            if in_code_block:
                # Closing fence
                in_code_block = False
                continue
            elif content_after_fence and not content_after_fence.startswith("```"):
                # Opening fence — skip the fence marker itself
                in_code_block = True
                continue
            else:
                # Empty opening fence or single-line fence
                in_code_block = not in_code_block
                continue

        # Inside a code block — include content but strip the fence
        if in_code_block:
            cleaned_lines.append(stripped)
            continue

        # Skip pure horizontal rules
        if re.match(r"^[-_*]{3,}\s*$", stripped):
            continue

        # Skip empty lines that are just formatting
        if not stripped:
            cleaned_lines.append("")
            continue

        # Remove Markdown heading markers (#### , ### , ## , # )
        # but preserve the heading text — these are structural markers
        line_clean = re.sub(r"^#{1,6}\s+", "", stripped)

        # Remove bold/italic markers
        line_clean = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", line_clean)
        line_clean = re.sub(r"_{1,3}(.*?)_{1,3}", r"\1", line_clean)

        # Remove inline code backticks
        line_clean = re.sub(r"`([^`]*)`", r"\1", line_clean)

        cleaned_lines.append(line_clean)

    return "\n".join(cleaned_lines)


def _normalize_whitespace(text: str) -> str:
    """Collapse excessive blank lines and normalize spacing."""
    # Collapse 3+ consecutive blank lines to 2
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    # Normalize trailing whitespace on each line
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(lines).strip()


def parse_markdown(path: str) -> str:
    """
    Parse a Markdown file and return clean text.

    Strips Markdown formatting artifacts while preserving structural
    markers (CHAPTER, PART, Section headings) that the hierarchy
    extractor depends on. Output format matches parse_pdf.

    Args:
        path: Path to the Markdown file.

    Returns:
        Clean text extracted from the Markdown file.

    Raises:
        FileNotFoundError: If the Markdown file does not exist.
    """
    md_path = Path(path)
    if not md_path.exists():
        raise FileNotFoundError(f"Markdown file not found: {path}")

    if md_path.suffix.lower() not in (".md", ".markdown", ".txt"):
        raise ValueError(f"Expected a .md/.markdown/.txt file, got: {md_path.suffix}")

    logger.info(f"Parsing Markdown: {path}")

    # Read raw content
    raw_text = md_path.read_text(encoding="utf-8")

    # Strip Markdown formatting
    text = _strip_markdown_formatting(raw_text)

    # Normalize whitespace
    text = _normalize_whitespace(text)

    if not text:
        logger.error(f"No text extracted from {path}.")
        return ""

    logger.info(
        f"Extracted {len(text)} characters from {md_path.name} "
        f"({len(text.splitlines())} lines)"
    )

    return text


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python parse_markdown.py <path_to_md>")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)
    result = parse_markdown(sys.argv[1])
    print(f"\n--- Extracted {len(result)} characters ---")
    print(result[:2000])
