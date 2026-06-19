"""
FAISS Index Builder for Legislative Intelligence Platform.

Builds a dense vector search index from extracted legislative sections:
  1. Chunks sections into ~512 token passages with overlap
  2. Embeds chunks using all-MiniLM-L6-v2 (CPU, 384-dim)
  3. Builds FAISS IndexFlatIP index (inner product = cosine on normalized vectors)
  4. Persists index to disk + chunk metadata to SQLite

Usage:
    from ingestion.build_faiss import build_faiss_index
    build_faiss_index(sections, index_path="data/faiss_index.bin",
                      metadata_db="data/chunk_metadata.db")
"""

import logging
import sqlite3
from pathlib import Path
from typing import Optional

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Try to import SectionData
try:
    from ingestion.extract_hierarchy import SectionData
except ImportError:
    from extract_hierarchy import SectionData


# --- Chunking ---

def _chunk_text(
    text: str,
    max_tokens: int = 512,
    overlap_tokens: int = 50,
    chars_per_token: float = 4.0,
) -> list[str]:
    """
    Split text into overlapping chunks of approximately max_tokens tokens.

    Uses character-based splitting with a token estimate (4 chars ≈ 1 token)
    rather than actual tokenization for speed. Splits on sentence boundaries
    where possible.

    Args:
        text: Input text to chunk.
        max_tokens: Maximum tokens per chunk (approximate).
        overlap_tokens: Number of overlapping tokens between chunks.
        chars_per_token: Character-to-token ratio estimate.

    Returns:
        List of text chunks.
    """
    max_chars = int(max_tokens * chars_per_token)
    overlap_chars = int(overlap_tokens * chars_per_token)

    if len(text) <= max_chars:
        return [text.strip()] if text.strip() else []

    chunks = []
    start = 0

    while start < len(text):
        end = start + max_chars

        if end < len(text):
            # Try to break at a sentence boundary
            # Look backwards from 'end' for a period, question mark, or newline
            search_region = text[max(start, end - 200):end]
            best_break = -1

            for sep in [". ", ".\n", "?\n", ";\n", "\n\n"]:
                last_sep = search_region.rfind(sep)
                if last_sep != -1:
                    best_break = max(start, end - 200) + last_sep + len(sep)
                    break

            if best_break > start:
                end = best_break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        # Move start forward, accounting for overlap
        start = end - overlap_chars
        if start >= len(text):
            break

    return chunks


def _create_metadata_db(db_path: str) -> sqlite3.Connection:
    """Create SQLite database for chunk metadata."""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            section_id TEXT NOT NULL,
            act_id TEXT NOT NULL,
            section_number TEXT,
            section_title TEXT,
            chapter TEXT,
            chunk_index INTEGER,
            text TEXT NOT NULL,
            char_count INTEGER
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_section_id ON chunks(section_id)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_act_id ON chunks(act_id)
    """)
    conn.commit()
    return conn


def build_faiss_index(
    sections: list[SectionData],
    index_path: str = "data/faiss_index.bin",
    metadata_db: str = "data/chunk_metadata.db",
    model_name: str = "all-MiniLM-L6-v2",
    max_tokens: int = 512,
    overlap_tokens: int = 50,
    batch_size: int = 64,
) -> dict:
    """
    Build FAISS index from extracted sections.

    Pipeline:
      1. Chunk sections into ~512 token passages with overlap
      2. Embed all chunks using sentence-transformers on CPU
      3. L2-normalize vectors (so inner product = cosine similarity)
      4. Build IndexFlatIP index
      5. Persist index + metadata

    Args:
        sections: List of SectionData from extract_hierarchy.
        index_path: Path to save FAISS index binary.
        metadata_db: Path to save chunk metadata SQLite.
        model_name: Sentence-transformers model name.
        max_tokens: Max tokens per chunk.
        overlap_tokens: Overlap between consecutive chunks.
        batch_size: Embedding batch size.

    Returns:
        Dict with stats: total_chunks, index_dim, index_path, metadata_db.
    """
    if not sections:
        logger.error("No sections provided for FAISS indexing.")
        return {}

    logger.info(f"Building FAISS index from {len(sections)} sections...")

    # --- Step 1: Chunk all sections ---
    all_chunks: list[dict] = []
    for section in sections:
        chunks = _chunk_text(section.full_text, max_tokens, overlap_tokens)
        for chunk_idx, chunk_text in enumerate(chunks):
            chunk_id = f"{section.id}_chunk_{chunk_idx}"
            all_chunks.append({
                "chunk_id": chunk_id,
                "section_id": section.id,
                "act_id": section.act_id,
                "section_number": section.number,
                "section_title": section.title,
                "chapter": section.chapter or "",
                "chunk_index": chunk_idx,
                "text": chunk_text,
            })

    logger.info(f"Created {len(all_chunks)} chunks from {len(sections)} sections")

    # --- Step 2: Load embedding model ---
    logger.info(f"Loading embedding model: {model_name}")
    model = SentenceTransformer(model_name, device="cpu")
    embedding_dim = model.get_sentence_embedding_dimension()
    logger.info(f"Embedding dimension: {embedding_dim}")

    # --- Step 3: Embed all chunks ---
    logger.info(f"Embedding {len(all_chunks)} chunks (batch_size={batch_size})...")
    texts = [c["text"] for c in all_chunks]

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,  # L2 normalize so IP = cosine
    )
    embeddings = np.array(embeddings, dtype=np.float32)
    logger.info(f"Embeddings shape: {embeddings.shape}")

    # --- Step 4: Build FAISS index ---
    index = faiss.IndexFlatIP(embedding_dim)  # Inner product (= cosine on normalized)
    index.add(embeddings)
    logger.info(f"FAISS index built: {index.ntotal} vectors, dim={embedding_dim}")

    # --- Step 5: Persist ---
    # Save FAISS index
    Path(index_path).parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, index_path)
    logger.info(f"FAISS index saved to {index_path}")

    # Save chunk metadata to SQLite
    conn = _create_metadata_db(metadata_db)
    conn.executemany(
        """INSERT OR REPLACE INTO chunks
           (chunk_id, section_id, act_id, section_number, section_title,
            chapter, chunk_index, text, char_count)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [(c["chunk_id"], c["section_id"], c["act_id"], c["section_number"],
          c["section_title"], c["chapter"], c["chunk_index"], c["text"],
          len(c["text"]))
         for c in all_chunks]
    )
    conn.commit()
    conn.close()
    logger.info(f"Chunk metadata saved to {metadata_db} ({len(all_chunks)} rows)")

    stats = {
        "total_chunks": len(all_chunks),
        "total_sections": len(sections),
        "embedding_dim": embedding_dim,
        "index_path": index_path,
        "metadata_db": metadata_db,
        "model_name": model_name,
    }
    return stats


def search_faiss(
    query: str,
    index_path: str = "data/faiss_index.bin",
    metadata_db: str = "data/chunk_metadata.db",
    model_name: str = "all-MiniLM-L6-v2",
    top_k: int = 10,
) -> list[dict]:
    """
    Search the FAISS index for similar chunks.

    Args:
        query: Natural language query text.
        index_path: Path to FAISS index binary.
        metadata_db: Path to chunk metadata SQLite.
        model_name: Sentence-transformers model name.
        top_k: Number of results to return.

    Returns:
        List of dicts with chunk metadata and similarity scores.
    """
    # Load index
    index = faiss.read_index(index_path)

    # Embed query
    model = SentenceTransformer(model_name, device="cpu")
    query_embedding = model.encode([query], normalize_embeddings=True)
    query_embedding = np.array(query_embedding, dtype=np.float32)

    # Search
    scores, indices = index.search(query_embedding, top_k)

    # Fetch metadata
    conn = sqlite3.connect(metadata_db)
    conn.row_factory = sqlite3.Row

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx == -1:
            continue

        # Look up chunk by its position (FAISS index position = insertion order)
        row = conn.execute(
            "SELECT * FROM chunks LIMIT 1 OFFSET ?", (int(idx),)
        ).fetchone()

        if row:
            result = dict(row)
            result["score"] = float(score)
            results.append(result)

    conn.close()
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  Build: python build_faiss.py build <text_file> <act_id>")
        print("  Search: python build_faiss.py search <query>")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)

    if sys.argv[1] == "build":
        if len(sys.argv) < 4:
            print("Usage: python build_faiss.py build <text_file> <act_id>")
            sys.exit(1)

        from pathlib import Path
        try:
            from ingestion.extract_hierarchy import extract_hierarchy
        except ImportError:
            from extract_hierarchy import extract_hierarchy

        text = Path(sys.argv[2]).read_text(encoding="utf-8")
        act_id = sys.argv[3]

        sections = extract_hierarchy(text, act_id)
        stats = build_faiss_index(sections)

        print(f"\n--- FAISS Index Built ---")
        for k, v in stats.items():
            print(f"  {k}: {v}")

    elif sys.argv[1] == "search":
        query = " ".join(sys.argv[2:])
        print(f"\nSearching for: '{query}'\n")

        results = search_faiss(query)
        for i, r in enumerate(results):
            print(f"  [{i+1}] Score: {r['score']:.4f}")
            print(f"      Section: {r['section_number']} — {r['section_title']}")
            print(f"      Chapter: {r['chapter']}")
            print(f"      Text: {r['text'][:150]}...")
            print()
