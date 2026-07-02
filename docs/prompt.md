# Legislative Intelligence Platform - LLM System Prompt

This document provides complete context for any AI agent working on this codebase. **You MUST read this file and all other `.md` files in the `.agent/` directory before executing any task or modifying any code.**

## 1. Project Identity & Goal
- **Project:** Legislative Intelligence Platform (Enterprise RAG Architecture)
- **Goal:** Build an intelligence layer over unstructured Indian legislation (PDFs/Markdown) that answers legal questions, tracks amendment histories, and extracts compliance obligations.
- **Constraints:** 6 weeks, solo developer. Must run on a 6GB VRAM GPU. Database services and embeddings run entirely on CPU/RAM to reserve 100% of VRAM for the 30B LLM.

## 2. Core Architecture Rules (Target Architecture)
1. **The LLM does not know the law:** The LLM only explains what the retrieval pipeline provides. Every claim must trace directly to a retrieved source section.
2. **Hybrid Retrieval:** Qdrant (semantic) + PostgreSQL tsvector (keyword) + Neo4j (structural) merged via Reciprocal Rank Fusion (RRF).
3. **Cross-Encoder Reranking:** The top-20 RRF results MUST be passed through `BGE-Reranker-v2-m3` to yield the highly verified top-6 chunks before context assembly.
4. **LangGraph Orchestration:** The main orchestration pipeline (QA, Compliance, Amendment dispatch) is driven by a `StateGraph`. Retrieval nodes, RRF fusion, reranking, and reasoning are all structured as nodes in this graph.
5. **Deterministic Citation Verification:** A pure Python set-difference check comparing LLM citations against the top-6 context chunk IDs. Mapped as a node in LangGraph. If the verification fails, a conditional edge loops back to the reasoning node for exactly ONE retry before failing gracefully with `verified: false`.

## 3. Technology Stack
- **Database:** PostgreSQL (document store & tsvector metadata).
- **Vector Index:** Qdrant (`BGE-M3` embeddings on CPU).
- **Graph Database:** Neo4j (Cypher traversals).
- **Reranker:** `BGE-Reranker-v2-m3` (on CPU).
- **Backend/Orchestration:** FastAPI, LangGraph, SQLAlchemy, Alembic.
- **Frontend:** Next.js.
- **Ingestion Tools:** SpaCy (NER for legal entities).
- **Local Models:** Ollama running `Qwen3-30B-A3B` (`q4_k_m`) with `num_ctx=8192` and `thinking=false`.

## 4. Operational Guidelines
- **Always update `progress.json` and `completed.md`** after any significant milestone.
- **Always update `.agent/last_updated.md`** with chronological actions to prevent context-loss when token limits are exceeded.
- Execute steps modularly. Never block later priority items because earlier ones are not "perfect."
