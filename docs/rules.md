# Legislative Intelligence Platform - Project Rules

These rules dictate the architectural and developmental boundaries for the project.

## 1. Core Philosophy
- **The LLM does not know the law.** The LLM must only explain what it reads from the retrieved text.
- Every factual claim made by the system must trace back to a specific retrieved source document.
- If the retrieval pipeline does not surface a section, it does not exist to the system.

## 2. Hardware & Resource Constraints
- **Target Hardware:** 6 GB VRAM available.
- **Resource Allocation:** 100% of the 6 GB VRAM is reserved for running the `Qwen3-30B-A3B` LLM via Ollama.
- **CPU Offloading:** All database services (PostgreSQL, Qdrant, Neo4j), Python orchestration logic, embedding models (`BGE-M3`), and cross-encoders (`BGE-Reranker-v2-m3`) MUST run strictly on the CPU and System RAM to prevent VRAM overflow.

## 3. Retrieval Architecture
- **Hybrid Retrieval Requirement:** Every search must combine:
  1. Semantic search (Qdrant via `BGE-M3`)
  2. Keyword search (PostgreSQL `tsvector`)
  3. Structural retrieval (Neo4j Cypher variable-length traversal)
- **Result Merging & Reranking:** Results from all three sources must be merged using Reciprocal Rank Fusion (RRF). The top 20 RRF results MUST be reranked using `BGE-Reranker-v2-m3`. Only the top 6 reranked results form the final context window.

## 4. Orchestration & Verification (LangGraph)
- **LangGraph Enforcement:** The entire reasoning pipeline must be modeled as a LangGraph `StateGraph`. Pure linear Python functions are not allowed for the main dispatch logic.
- **Intent Dispatch:** The Entry Node must route queries (QA, Compliance, Amendment) using conditional edges.
- **Deterministic Citation Verification:** A Python-level set-difference check (`invalid = cited_ids - context_ids`) must verify citations as a LangGraph node.
- **The Retry Loop:** If citation verification fails, LangGraph must use a conditional edge to loop back to the reasoning node exactly ONCE. If it fails again, it must return `verified: false`.

## 5. Technology Stack Requirements
- **DO Use:** LangGraph for orchestration, Qdrant for vectors, Neo4j for graphs, PostgreSQL for raw documents, `BGE-M3` for embeddings, `BGE-Reranker-v2-m3` for cross-encoding, and `Qwen3-30B-A3B` (via Ollama `q4_k_m`) for reasoning.
- **DO NOT Use:** In-memory FAISS indices, local NetworkX files, generic SentenceTransformers, or the old multi-LLM (8B/1.7B) check cascade.

## 6. Configuration & Modularity
- **Configurable Functions:** The system must include a centralized configuration file (e.g., `config.yaml` or `.env`) that makes it possible to manually toggle, filter out, or disable specific functions or agents (e.g., turning off the reranker, skipping graph traversal, or disabling specific citation retries) without modifying the core code.

## 7. Output Contract
- All final API interactions containing LLM generated output must adhere to a strict structured JSON format, including answer text, an array of verified citations, a `verified` boolean flag, and processing metadata.

## 8. Agent Context Protocol
- **MANDATORY CHECK:** Before creating any new files or running any tasks, you MUST read all `.md` files located in the `.agent/` directory (e.g., `prompt.md`, `last_updated.md`, `rules.md`). This guarantees that context, architectural rules, and project states are preserved even if token limits are exceeded.
