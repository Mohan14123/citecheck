# Legislative Intelligence Platform
## Enterprise RAG Architecture — Project Prompt & Build Guide

---

> **Hardware:** 6 GB VRAM GPU limit. Databases/Embeddings run on CPU.
> **Primary Model:** Qwen3-30B-A3B (Q4_K_M via Ollama)
> **Goal:** Production-grade, hallucination-free legal intelligence
> **Timeline:** 6 weeks, solo developer

---

## Table of Contents

1. [Why This Project Exists](#1-why-this-project-exists)
2. [What This System Does](#2-what-this-system-does)
3. [How It Is Built](#3-how-it-is-built)
4. [Timeline & Migration Plan](#4-timeline--migration-plan)
5. [Repository Structure](#5-repository-structure)
6. [Honest Limitations](#6-honest-limitations)

---

## 1. Why This Project Exists

Indian legislation exists as dense, unstructured PDF documents. There is no public API. There is no way to ask a legal question and receive a verified, source-backed answer. A citizen or developer who wants to understand the Companies Act 2013 must manually search hundreds of pages, cross-reference amendments, and trust that they found the current operative text.

This project builds an enterprise-grade intelligence layer on top of that raw legislative material. The system answers legal questions, tracks amendment histories, and extracts compliance obligations — with every claim rigorously verified against a retrieved source section.

---

> ### The One Principle Worth Memorising
>
> **The LLM does not know the law.**
> The LLM reads the law from the database and explains what it found.
> Every claim it makes must trace back to a retrieved source document.
> If the retrieval pipeline did not surface it, it does not exist as far as this system is concerned.

---

### Why Not Just Use ChatGPT?

General-purpose LLMs answer legal questions from parametric memory — from patterns learned during training. This produces three problems for legislative use:

- The model may cite a section that was subsequently amended or repealed.
- The model cannot distinguish between the original enactment text and post-amendment text.
- There is no mechanism to verify which source the model is actually drawing from.

This system decouples retrieval from reasoning. The model sees only what the retrieval pipeline provides. A deterministic Python verification step guarantees that every section the model cites was actually retrieved. This is not a prompt engineering trick — it is a hard architectural boundary.

---

## 2. What This System Does

### Core Capabilities

| Capability | What It Does | Key Mechanism |
|---|---|---|
| Legal Search | Natural language query returns ranked relevant sections | Qdrant + Postgres + Neo4j hybrid retrieval |
| Citation Q&A | Ask a legal question, get a verified sourced answer | LangGraph Orchestration + Citation Verifier |
| Amendment Tracking | Full history of changes to any section with diff view | Neo4j Graph — AMENDS edges |
| Compliance Extraction | Obligations, deadlines, penalties for a given entity type | Cypher Traversal + Main LLM structuring |
| Context Distillation | Filters huge legal results down to the absolute best | BGE-Reranker-v2-m3 Cross-Encoder |

### What Makes This Architecturally Different

- **LangGraph Orchestration** — The entire workflow is a cyclic state machine. If the LLM hallucinates a citation, the graph forces a retry loop automatically.
- **Enterprise Hybrid Retrieval** — We do not rely on a single vector database. We run parallel searches against Qdrant (Semantic via BGE-M3), PostgreSQL (Keyword via tsvector), and Neo4j (Structural via Cypher).
- **RRF + Reranking** — Results are merged using Reciprocal Rank Fusion, and the top-20 are strictly filtered by a cross-encoder (`BGE-Reranker-v2-m3`) down to a highly verified top-6 context window.
- **Hardware Boundary Design** — The heavy 30B LLM takes 100% of the VRAM. All other services (Databases, Embedders, Rerankers) are forced onto the CPU/RAM.

---

## 3. How It Is Built

### 3.1 The Agentic LLM Stack

| Role | Model | Hardware | Purpose |
|---|---|---|---|
| Main Reasoner | Qwen3-30B-A3B (Q4_K_M) | GPU (~6GB VRAM) | Read retrieved context, reason, and output structured JSON with citations. |
| Embedder | BGE-M3 | CPU / RAM | Translate legal text into high-dimensional vectors for semantic search. |
| Reranker | BGE-Reranker-v2-m3 | CPU / RAM | Cross-encode the query against retrieved chunks to filter noise. |

### 3.2 The Database Stack

Three enterprise databases run via `docker-compose`.

- **PostgreSQL (Document Store)** — Holds the raw text and metadata. Uses a `tsvector` column with a GIN index for lightning-fast explicit keyword matching.
- **Qdrant (Vector Store)** — Holds the BGE-M3 embeddings. Configured with `Distance.COSINE` and rich payload storage for metadata filtering.
- **Neo4j (Knowledge Graph)** — Stores Acts, Sections, Authorities, and Penalties as nodes. Uses Cypher variable-length queries to traverse `REFERENCES` and `AMENDS` edges.

### 3.3 The LangGraph Execution Flow

```
User Query
    |
    v
[ Entry Node ] --> Conditional Intent Dispatch (QA, Compliance, Amendment)
    |
    v
[ Parallel Retrieval ] --> Qdrant  |  PostgreSQL  |  Neo4j
    |
    v
[ RRF Fusion ] --> Merges results to top 20
    |
    v
[ BGE-Reranker ] --> Filters down to top 6 best chunks
    |
    v
[ Reasoning Node ] --> Qwen3-30B generates JSON answer & citations
    |
    v
[ Citation Verification Node ] --> Pure Python set math: (cited_ids - context_ids)
    |
    +-- INVALID CITATIONS? (Retry < 1) --> Loop back to [ Reasoning Node ] with strict prompt
    |
    v
[ Format Node ] --> Return JSON to User (verified: true/false)
```

### 3.4 Configurable Modularity

The system relies on a central configuration file (`.env` or `config.yaml`). This ensures that specific LangGraph nodes can be bypassed without rewriting code.
- `ENABLE_RERANKER=false` (Skips the cross-encoder node)
- `ENABLE_NEO4J=true` (Toggles graph search inclusion)

---

## 4. Timeline & Migration Plan

This project is currently migrating from its initial "Student Edition" (FAISS/NetworkX/Linear Python) to the target Enterprise architecture.

### Priorities (To Be Executed Independently)
- **Priority 1:** Build the Citation Verification Agent (Pure Python set logic).
- **Priority 2:** Wrap orchestration in LangGraph + integrate the BGE-Reranker.
- **Priority 3:** Swap FAISS for Qdrant via Docker.
- **Priority 4:** Swap NetworkX for Neo4j via Docker + Cypher queries.
- **Priority 5:** Swap generic SentenceTransformers for `BGE-M3`.
- **Priority 6:** Swap Qwen 8B for `Qwen3-30B-A3B` in Ollama.

---

## 5. Repository Structure

```
lip/
├── README.md
├── docker-compose.yml          # PostgreSQL, Qdrant, Neo4j
├── .env                        # Centralized toggles and secrets
│
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py             # FastAPI entry point
│   │   ├── graph/              # LangGraph definitions
│   │   │   ├── state.py        # TypedDict state
│   │   │   └── workflow.py     # Nodes and Edges
│   │   ├── retrieval/
│   │   │   ├── qdrant_search.py
│   │   │   ├── postgres_search.py
│   │   │   ├── neo4j_search.py
│   │   │   └── fusion.py       # RRF + BGE Reranker
│   │   ├── agents/
│   │   │   ├── citation_verification.py
│   │   │   └── reasoning.py    # Qwen3 caller
│   │   ├── routers/
│   │   │   └── search.py
│   │   └── models/
│   │       ├── db_models.py    # SQLAlchemy
│   │       └── schemas.py      # Pydantic
│
├── ingestion/
│   ├── parse_pdf.py
│   ├── extract_entities.py
│   ├── rebuild_stores.py       # Pushes to Postgres, Qdrant, Neo4j
│   └── run_ingestion.py
│
├── frontend/                   # Next.js Application
└── data/                       # PDFs and Markdown Acts
```

---

## 6. Honest Limitations

Being clear about limitations shows maturity.

| Limitation | Reality | How To Address It |
|---|---|---|
| Inference speed | Running a 30B model on limited VRAM is slow | Offloading databases to CPU keeps the 30B running. Latency is expected and acceptable for this hardware tier. |
| Entity extraction | SpaCy will miss some obscure legal cross-references | The graph relies on what SpaCy finds. Future production iterations would require human-in-the-loop review. |
| BGE-M3/Reranker overhead | CPU execution of embeddings/cross-encoders adds ~2 seconds to retrieval | This is a necessary trade-off to protect the VRAM for the LLM. |