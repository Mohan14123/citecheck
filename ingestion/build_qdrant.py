"""
Qdrant Vector Store Builder for Legislative Intelligence Platform.

Replaces the old FAISS index builder. Uses BGE-M3 embeddings (1024-dim)
and pushes vectors with rich metadata payloads to Qdrant.

Runs entirely on CPU to reserve GPU VRAM for the LLM.

Usage:
    from ingestion.build_qdrant import build_qdrant_index
    stats = build_qdrant_index(chunks, collection_name="legal_chunks")
"""

import logging
import sys
import time
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    PayloadSchemaType,
)

logger = logging.getLogger(__name__)

# Try to import LegalChunk
try:
    from ingestion.hierarchical_chunker import LegalChunk
except ImportError:
    from hierarchical_chunker import LegalChunk


# ── BGE-M3 Embedding Singleton ──────────────────────────────
_embedder = None


def _get_embedder():
    """Load BGE-M3 embedding model on CPU (singleton)."""
    global _embedder
    if _embedder is None:
        logger.info("Loading BGE-M3 embedding model on CPU...")
        start = time.time()
        from FlagEmbedding import BGEM3FlagModel

        _embedder = BGEM3FlagModel(
            "BAAI/bge-m3",
            use_fp16=False,  # CPU — no fp16
        )
        logger.info(f"BGE-M3 loaded in {time.time() - start:.1f}s")
    return _embedder


def _embed_texts(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """
    Embed a list of texts using BGE-M3 (dense vectors only for Qdrant).

    BGE-M3 produces dense (1024-dim), sparse, and ColBERT vectors.
    We use only the dense vectors for Qdrant cosine similarity search.

    Args:
        texts: List of text strings to embed.
        batch_size: Batch size for embedding (CPU-bound, keep moderate).

    Returns:
        List of 1024-dim float vectors.
    """
    model = _get_embedder()
    logger.info(
        f"Embedding {len(texts)} texts with BGE-M3 (batch_size={batch_size})..."
    )

    start = time.time()
    output = model.encode(
        texts,
        batch_size=batch_size,
        max_length=512,  # Reasonable max for legal chunks
    )

    # BGE-M3 returns dict with 'dense_vecs', 'lexical_weights', 'colbert_vecs'
    dense_vectors = output["dense_vecs"].tolist()

    elapsed = time.time() - start
    logger.info(
        f"Embedded {len(texts)} texts in {elapsed:.1f}s "
        f"({len(texts) / max(elapsed, 0.01):.1f} texts/sec), dim={len(dense_vectors[0])}"
    )

    return dense_vectors


def build_qdrant_index(
    chunks: list[LegalChunk],
    qdrant_url: str = "http://localhost:6333",
    collection_name: str = "legal_chunks",
    batch_size: int = 32,
    recreate: bool = False,
) -> dict:
    """
    Build a Qdrant vector index from LegalChunks.

    Steps:
      1. Connect to Qdrant
      2. (Re)create the collection with cosine distance and 1024 dims
      3. Embed all chunk texts with BGE-M3
      4. Upsert vectors with full metadata payloads

    Args:
        chunks: List of LegalChunk objects from hierarchical_chunker.
        qdrant_url: Qdrant server URL.
        collection_name: Name of the Qdrant collection.
        batch_size: Batch size for embedding and upserting.
        recreate: If True, drop and recreate the collection.

    Returns:
        Dict with build statistics.
    """
    if not chunks:
        logger.warning("No chunks provided for Qdrant indexing.")
        return {"total_chunks": 0}

    start_time = time.time()

    # ── Connect to Qdrant ──
    logger.info(f"Connecting to Qdrant at {qdrant_url}...")
    client = QdrantClient(url=qdrant_url, timeout=60)

    # ── Create/Recreate Collection ──
    embedding_dim = 1024  # BGE-M3 dense dimension

    if recreate or not client.collection_exists(collection_name):
        logger.info(
            f"{'Recreating' if recreate else 'Creating'} collection '{collection_name}' (dim={embedding_dim}, cosine)..."
        )
        client.recreate_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(
                size=embedding_dim,
                distance=Distance.COSINE,
            ),
        )

        # Create payload indexes for metadata filtering (CHG-004)
        for field_name, schema_type in [
            ("act_id", PayloadSchemaType.KEYWORD),
            ("year", PayloadSchemaType.INTEGER),
            ("chapter", PayloadSchemaType.KEYWORD),
            ("section_number", PayloadSchemaType.KEYWORD),
            ("jurisdiction", PayloadSchemaType.KEYWORD),
        ]:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field_name,
                field_schema=schema_type,
            )
        logger.info("Created payload indexes for metadata filtering")
    else:
        logger.info(
            f"Collection '{collection_name}' already exists. Appending vectors."
        )

    # ── Embed Texts ──
    texts = [chunk.text for chunk in chunks]
    vectors = _embed_texts(texts, batch_size=batch_size)

    import hashlib

    # ── Upsert in Batches ──
    logger.info(f"Upserting {len(chunks)} vectors to Qdrant...")
    upsert_batch_size = 100

    for i in range(0, len(chunks), upsert_batch_size):
        batch_chunks = chunks[i : i + upsert_batch_size]
        batch_vectors = vectors[i : i + upsert_batch_size]

        points = []
        for chunk, vec in zip(batch_chunks, batch_vectors):
            # Generate deterministic UUID from chunk_id
            hash_id = hashlib.md5(chunk.chunk_id.encode("utf-8")).hexdigest()
            point_id = f"{hash_id[:8]}-{hash_id[8:12]}-{hash_id[12:16]}-{hash_id[16:20]}-{hash_id[20:]}"

            points.append(
                PointStruct(
                    id=point_id,
                    vector=vec,
                    payload=chunk.to_payload(),
                )
            )

        client.upsert(
            collection_name=collection_name,
            points=points,
        )

        if (i + upsert_batch_size) % 500 == 0 or i + upsert_batch_size >= len(chunks):
            logger.info(
                f"  Upserted {min(i + upsert_batch_size, len(chunks))}/{len(chunks)} vectors"
            )

    # ── Verify ──
    collection_info = client.get_collection(collection_name)
    actual_count = collection_info.points_count

    elapsed = time.time() - start_time

    stats = {
        "total_chunks": len(chunks),
        "vectors_upserted": actual_count,
        "embedding_dim": embedding_dim,
        "collection_name": collection_name,
        "build_time_s": round(elapsed, 2),
        "match": actual_count == len(chunks),
    }

    logger.info(
        f"Qdrant build complete: {actual_count} vectors in '{collection_name}' "
        f"({elapsed:.1f}s). Match: {'✓' if stats['match'] else '✗'}"
    )

    return stats


if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(
        description="Build Qdrant index from a legislation file"
    )
    parser.add_argument("--file", required=True, help="Path to markdown/pdf file")
    parser.add_argument("--act-id", required=True, help="Act identifier slug")
    parser.add_argument("--act-name", required=True, help="Human-readable Act name")
    parser.add_argument("--year", type=int, required=True, help="Year of the Act")
    parser.add_argument("--qdrant-url", default="http://localhost:6333")
    parser.add_argument("--collection", default="legal_chunks")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    from ingestion.parse_markdown import parse_markdown
    from ingestion.extract_hierarchy import extract_hierarchy
    from ingestion.hierarchical_chunker import hierarchical_chunk

    raw_text = parse_markdown(args.file)
    sections = extract_hierarchy(raw_text, args.act_id, args.act_name, args.year)
    chunks = hierarchical_chunk(sections, args.act_id, args.act_name, args.year)

    stats = build_qdrant_index(
        chunks,
        qdrant_url=args.qdrant_url,
        collection_name=args.collection,
        batch_size=args.batch_size,
    )

    print(f"\n{stats}")
