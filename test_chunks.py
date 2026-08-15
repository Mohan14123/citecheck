import sys
from ingestion.parse_markdown import parse_markdown
from ingestion.extract_hierarchy import extract_hierarchy
from ingestion.hierarchical_chunker import hierarchical_chunk

raw_text = parse_markdown("data/companies_act_2013.md")
sections = extract_hierarchy(raw_text, "companies_act_2013", "Companies Act 2013", 2013)
chunks = hierarchical_chunk(sections, "companies_act_2013", "Companies Act 2013", 2013)

chunk_ids = [c.chunk_id for c in chunks]
print(f"Total chunks: {len(chunk_ids)}")
print(f"Unique chunk IDs: {len(set(chunk_ids))}")
