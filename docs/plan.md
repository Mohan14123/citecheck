# Legislative Intelligence Platform — Master Workflow Plan

---

## Title

**Enterprise RAG Migration & Full-Stack Build-out** — Migrating from the Student Edition (FAISS + NetworkX + multi-LLM cascade) to the production-grade Enterprise Architecture (Qdrant + Neo4j + LangGraph + BGE-M3 + Qwen3-30B-A3B).

---

## Why We Are Going To Do It

The current codebase is a working **Student Edition** prototype:
- **FAISS** (in-memory, flat index, `all-MiniLM-L6-v2` 384-dim) — No metadata filtering, no persistence beyond a `.bin` file, no scalability.
- **NetworkX** (in-memory GraphML) — No query language, no variable-length traversal, no amendment edge support.
- **Multi-LLM cascade** (Qwen3-8B main + 3× Qwen3-1.7B checkers) — Fragile, sequential, no state machine, no retry loop.
- **No Reranker** — RRF merges raw scores without cross-encoder filtering.
- **No LangGraph** — `pipeline.py` is an empty stub; orchestration logic doesn't exist yet.
- **Generic Embeddings** — `all-MiniLM-L6-v2` (384-dim) lacks multi-lingual and legal domain coverage.
- **No Hierarchical Chunking** — Fixed token-size splits break legal structure.
- **No Intent Classification** — All queries treated identically.
- **No Confidence Scoring, Query Rewriting, or Caching.**

The target architecture (documented in `docs/info.md`, `docs/rules.md`, `docs/finally_changes.md`) mandates:
- Enterprise databases (Qdrant, Neo4j, PostgreSQL) via Docker
- BGE-M3 embeddings (1024-dim, dense+sparse+multi-vector)
- BGE-Reranker-v2-m3 cross-encoder reranking
- LangGraph StateGraph with cyclic citation verification
- Single Qwen3-30B-A3B (MoE, 3B active) replacing the entire multi-LLM stack
- Hierarchical legal-structure-aware chunking
- Intent routing, query rewriting, metadata filtering, confidence scoring

**The gap is significant.** Nearly every retrieval, generation, and orchestration module must be rewritten or replaced.

---

## What We Are Going To Do

### Gap Analysis: Current State → Target State

| Component | Current (Student Edition) | Target (Enterprise) | Action |
|---|---|---|---|
| Vector Store | FAISS `IndexFlatIP` + SQLite metadata | Qdrant (`Distance.COSINE`, payload filtering) | **REPLACE** |
| Embeddings | `all-MiniLM-L6-v2` (384-dim) | `BGE-M3` (1024-dim, dense+sparse+multi-vector) | **REPLACE** |
| Graph DB | NetworkX (GraphML file) | Neo4j (Cypher, Docker) | **REPLACE** |
| Reranker | None | `BGE-Reranker-v2-m3` (CPU) | **NEW** |
| LLM | Qwen3-8B + 3× Qwen3-1.7B | Qwen3-30B-A3B (Q4_K_M, 6GB VRAM) | **REPLACE** |
| Orchestration | Empty `pipeline.py` | LangGraph `StateGraph` | **NEW** |
| Citation Verify | Empty `citation_check.py` | Deterministic set-diff + retry loop | **NEW** |
| Chunking | Fixed token-size | Hierarchical (Act→Chapter→Part→Section) | **REWRITE** |
| Intent Router | None | Conditional edge dispatch (QA/Compliance/Amendment) | **NEW** |
| Query Rewriting | None | LLM-based query optimization | **NEW** |
| Metadata Filtering | None | Pre-retrieval filter by act/year/jurisdiction | **NEW** |
| Confidence Score | None | Multi-signal composite score | **NEW** |
| Caching | None | Embedding + retrieval + response caching | **NEW** |
| Docker Services | PostgreSQL only | PostgreSQL + Qdrant + Neo4j | **EXPAND** |
| Config Toggles | Basic `.env` | Full pipeline toggle system (`config.yaml`) | **EXPAND** |
| Frontend | Empty `src/app/` | Next.js chat UI with citations | **NEW** |
| API Routers | `search.py` only; qa/amendments/compliance/admin are empty stubs | Full REST API suite | **IMPLEMENT** |

### Files Requiring Changes

**DELETE / DEPRECATE:**
- `ingestion/build_faiss.py` → replaced by Qdrant ingestion
- `ingestion/build_graph.py` → replaced by Neo4j ingestion
- `ingestion/rebuild_stores.py` → replaced by Qdrant + Neo4j rebuild
- `backend/app/retrieval/faiss_search.py` → replaced by `qdrant_search.py`
- `backend/app/retrieval/graph_search.py` → replaced by `neo4j_search.py`
- `backend/app/llm/check_llm.py` → eliminated (no multi-LLM cascade)
- `backend/app/llm/auth_llm.py` → eliminated
- `data/faiss_index.bin` + `data/chunk_metadata.db` → no longer needed

**NEW FILES:**
- `backend/app/retrieval/qdrant_search.py`
- `backend/app/retrieval/neo4j_search.py`
- `backend/app/retrieval/reranker.py`
- `backend/app/graph/state.py` (LangGraph TypedDict)
- `backend/app/graph/workflow.py` (LangGraph nodes + edges)
- `backend/app/graph/nodes/` (intent, retrieval, fusion, rerank, reasoning, citation_verify, format)
- `backend/app/agents/reasoning.py` (Qwen3-30B caller)
- `backend/app/agents/citation_verification.py` (deterministic set-diff)
- `ingestion/build_qdrant.py`
- `ingestion/build_neo4j.py`
- `ingestion/hierarchical_chunker.py`
- `config.yaml` (pipeline toggles)

**MODIFY:**
- `docker-compose.yml` — add Qdrant + Neo4j services
- `.env` — add Qdrant/Neo4j URLs, BGE model names, toggle flags
- `backend/requirements.txt` — add langgraph, qdrant-client, neo4j, FlagEmbedding
- `backend/app/retrieval/rrf_merge.py` — adapt to new result schemas
- `backend/app/retrieval/postgres_search.py` — add metadata filtering
- `backend/app/routers/qa.py` — implement using LangGraph
- `backend/app/routers/amendments.py` — implement with Neo4j
- `backend/app/routers/compliance.py` — implement with Neo4j
- `backend/app/routers/admin.py` — implement ingestion trigger
- `backend/app/llm/main_llm.py` — implement Qwen3-30B Ollama caller
- `backend/app/models/schemas.py` — add LangGraph state schemas
- `ingestion/run_ingestion.py` — rewire to Qdrant + Neo4j targets

---

## How We Are Going To Implement

### Implementation Strategy: Bottom-Up, Module-by-Module

Each phase is designed to be independently testable. We never break a working system — the Student Edition retrieval stays functional until each Enterprise replacement is verified.

**Phase 0 — Infrastructure Expansion**
1. Expand `docker-compose.yml` with Qdrant (port 6333) and Neo4j (ports 7474, 7687)
2. Create `config.yaml` with all pipeline toggles
3. Update `.env` with new service URLs and model names
4. Update `requirements.txt` with enterprise dependencies
5. Pull `Qwen3-30B-A3B` via Ollama

**Phase 1 — Ingestion Pipeline Rewrite**
1. Implement `hierarchical_chunker.py` (Act→Chapter→Part→Section→Subsection)
2. Implement `build_qdrant.py` (BGE-M3 embeddings → Qdrant with rich payloads)
3. Implement `build_neo4j.py` (Cypher CREATE for Act/Section/Amendment/Authority nodes, REFERENCES/AMENDS/IMPOSES edges)
4. Modify `run_ingestion.py` to target new stores
5. Add rich metadata extraction during ingestion (CHG-002)

**Phase 2 — Retrieval Layer Replacement**
1. Implement `qdrant_search.py` (BGE-M3 query embedding → Qdrant search with metadata filtering)
2. Implement `neo4j_search.py` (Cypher variable-length traversal)
3. Implement `reranker.py` (BGE-Reranker-v2-m3 cross-encoder, CPU)
4. Adapt `rrf_merge.py` for new result schemas
5. Add metadata filtering to `postgres_search.py`

**Phase 3 — LangGraph Orchestration**
1. Define `state.py` (TypedDict with query, intent, retrieval results, context, answer, citations, retry_count, verified)
2. Build individual node functions (intent_dispatch, parallel_retrieve, rrf_fuse, rerank, assemble_context, reason, verify_citations, format_output)
3. Wire nodes into `workflow.py` StateGraph with conditional edges
4. Implement the citation verification retry loop

**Phase 4 — Generation & Verification**
1. Implement `reasoning.py` (Qwen3-30B-A3B Ollama caller, JSON output)
2. Implement `citation_verification.py` (set-diff check)
3. Implement intent classification node
4. Implement query rewriting node (CHG-006)

**Phase 5 — API Layer**
1. Implement `qa.py` router (POST /v1/qa → LangGraph invocation)
2. Implement `amendments.py` router (GET /v1/amendments/:id → Neo4j temporal traversal)
3. Implement `compliance.py` router (POST /v1/compliance/extract → Neo4j + LLM)
4. Implement `admin.py` router (POST /v1/admin/ingest → trigger pipeline)

**Phase 6 — Frontend (Next.js)**
1. ChatGPT-style chat interface
2. CitationCard component with source links
3. AmendmentDiffViewer component
4. ComplianceTable component
5. Admin job status dashboard

**Phase 7 — Polish & Optimization**
1. Confidence scoring (CHG-008)
2. Retrieval caching (CHG-007)
3. Context optimization (CHG-010)
4. User feedback collection (CHG-012)
5. End-to-end testing + demo

---

## Data We Are Going To Use

| Data Source | Format | Size | Status |
|---|---|---|---|
| Companies Act 2013 | Markdown (`.md`) | 1.27 MB, 440 sections | ✅ Ingested |
| IT Act 2000 | Markdown (`.md`) | 127 KB, 86 sections | ✅ Ingested |
| Consumer Protection Act 2019 | Markdown (`.md`) | 194 KB, 7 sections | ✅ Ingested |
| Companies Act 2013 | PDF (original) | 3.28 MB | Available |
| Consumer Protection Bill 2019 | PDF | 305 KB | Available |
| IT Act 2000 (Updated) | PDF | 832 KB | Available |

**Total Corpus:** 3 Acts, 533 sections, ~1.6 MB text, currently in PostgreSQL + FAISS + NetworkX.
**Target Re-ingestion:** All 533 sections → Qdrant (BGE-M3 vectors) + Neo4j (knowledge graph) + PostgreSQL (unchanged).

---

## Tools We Are Going To Use

### AI / ML Models
| Tool | Purpose | Hardware | Version |
|---|---|---|---|
| Qwen3-30B-A3B | Main reasoner (Q&A, compliance, amendments) | GPU (6GB VRAM, Q4_K_M) | via Ollama |
| BGE-M3 | Dense+sparse embeddings (1024-dim) | CPU | FlagEmbedding |
| BGE-Reranker-v2-m3 | Cross-encoder reranking | CPU | FlagEmbedding |
| SpaCy `en_core_web_md` | Legal NER (obligations, penalties, authorities) | CPU | 3.7+ |

### Databases
| Tool | Purpose | Port |
|---|---|---|
| PostgreSQL 15 | Document store, tsvector keyword search | 5432 |
| Qdrant | Vector store (cosine similarity) | 6333 |
| Neo4j | Knowledge graph (Cypher traversals) | 7687 |

### Backend Stack
| Tool | Purpose |
|---|---|
| FastAPI | REST API framework |
| LangGraph | Agentic orchestration (StateGraph) |
| SQLAlchemy + Alembic | ORM + migrations |
| Pydantic v2 | Data validation / schemas |
| Uvicorn | ASGI server |
| httpx | Async HTTP client (Ollama calls) |
| qdrant-client | Qdrant Python SDK |
| neo4j (driver) | Neo4j Python driver |

### Frontend
| Tool | Purpose |
|---|---|
| Next.js 14 | React framework |
| Pure CSS | Styling (no Tailwind) |

### Infrastructure
| Tool | Purpose |
|---|---|
| Docker Compose | Multi-service orchestration |
| Ollama | Local LLM serving |
| Git + GitHub | Version control |

### Ingestion
| Tool | Purpose |
|---|---|
| pdfminer.six | PDF text extraction |
| FlagEmbedding | BGE-M3 embedding generation |

---

## Module Inventory & Intended Purpose

### Ingestion Modules

| Module | Purpose | Status |
|---|---|---|
| `ingestion/parse_pdf.py` | Extract text from PDF (pdfminer.six + OCR fallback) | ✅ Done |
| `ingestion/parse_markdown.py` | Strip markdown, preserve section structure | ✅ Done |
| `ingestion/extract_hierarchy.py` | Em-dash pattern matching to extract Act→Section hierarchy | ✅ Done (needs hierarchical chunking upgrade) |
| `ingestion/extract_entities.py` | SpaCy NER for legal entities (30 custom patterns) | ✅ Done |
| `ingestion/hierarchical_chunker.py` | **[NEW]** Chunk by legal hierarchy instead of fixed token size | ❌ To Build |
| `ingestion/build_qdrant.py` | **[NEW]** BGE-M3 embed + push to Qdrant with metadata payloads | ❌ To Build |
| `ingestion/build_neo4j.py` | **[NEW]** Create Neo4j nodes/edges via Cypher | ❌ To Build |
| `ingestion/db_writer.py` | Upsert Act + Sections to PostgreSQL | ✅ Done |
| `ingestion/run_ingestion.py` | CLI orchestrator with validation | ✅ Done (needs rewiring) |
| `ingestion/build_faiss.py` | ~~FAISS index builder~~ | 🗑️ To Deprecate |
| `ingestion/build_graph.py` | ~~NetworkX graph builder~~ | 🗑️ To Deprecate |
| `ingestion/rebuild_stores.py` | ~~Combined FAISS+Graph rebuild~~ | 🗑️ To Deprecate |

### Backend — Retrieval Modules

| Module | Purpose | Status |
|---|---|---|
| `backend/app/retrieval/qdrant_search.py` | **[NEW]** Semantic search via BGE-M3 → Qdrant | ❌ To Build |
| `backend/app/retrieval/neo4j_search.py` | **[NEW]** Structural retrieval via Cypher traversal | ❌ To Build |
| `backend/app/retrieval/reranker.py` | **[NEW]** BGE-Reranker-v2-m3 cross-encoder (top-20 → top-6) | ❌ To Build |
| `backend/app/retrieval/postgres_search.py` | Keyword search via tsvector | ✅ Done (needs metadata filtering) |
| `backend/app/retrieval/rrf_merge.py` | Reciprocal Rank Fusion merge | ✅ Done (needs schema adaptation) |
| `backend/app/retrieval/faiss_search.py` | ~~FAISS semantic search~~ | 🗑️ To Deprecate |
| `backend/app/retrieval/graph_search.py` | ~~NetworkX BFS traversal~~ | 🗑️ To Deprecate |

### Backend — LangGraph Orchestration

| Module | Purpose | Status |
|---|---|---|
| `backend/app/graph/state.py` | **[NEW]** TypedDict state definition for LangGraph | ❌ To Build |
| `backend/app/graph/workflow.py` | **[NEW]** StateGraph nodes, edges, conditional routing | ❌ To Build |
| `backend/app/graph/nodes/intent.py` | **[NEW]** Intent classification (QA/Compliance/Amendment) | ❌ To Build |
| `backend/app/graph/nodes/retrieval.py` | **[NEW]** Parallel hybrid retrieval node | ❌ To Build |
| `backend/app/graph/nodes/fusion.py` | **[NEW]** RRF fusion node | ❌ To Build |
| `backend/app/graph/nodes/rerank.py` | **[NEW]** Cross-encoder reranking node | ❌ To Build |
| `backend/app/graph/nodes/reasoning.py` | **[NEW]** Qwen3-30B LLM call node | ❌ To Build |
| `backend/app/graph/nodes/verify.py` | **[NEW]** Citation verification node | ❌ To Build |
| `backend/app/graph/nodes/format.py` | **[NEW]** Output formatting node | ❌ To Build |

### Backend — Agents & LLM

| Module | Purpose | Status |
|---|---|---|
| `backend/app/agents/reasoning.py` | **[NEW]** Qwen3-30B-A3B Ollama client, JSON output | ❌ To Build |
| `backend/app/agents/citation_verification.py` | **[NEW]** Deterministic set-diff citation check | ❌ To Build |
| `backend/app/llm/main_llm.py` | ~~Qwen3-8B caller~~ → rewrite for 30B | 🔄 To Rewrite |
| `backend/app/llm/check_llm.py` | ~~Check LLM scorer~~ | 🗑️ To Deprecate |
| `backend/app/llm/auth_llm.py` | ~~Auth LLM hallucination scan~~ | 🗑️ To Deprecate |
| `backend/app/llm/translate.py` | IndicTrans2 translation (future) | ⏸️ Deferred |
| `backend/app/pipeline.py` | ~~Linear pipeline~~ → replaced by LangGraph | 🗑️ To Deprecate |
| `backend/app/verification/citation_check.py` | ~~Old citation check~~ → replaced by LangGraph node | 🗑️ To Deprecate |

### Backend — API Routers

| Module | Purpose | Status |
|---|---|---|
| `backend/app/routers/search.py` | POST /v1/search — hybrid retrieval | ✅ Done (needs Qdrant/Neo4j swap) |
| `backend/app/routers/qa.py` | POST /v1/qa — LangGraph Q&A pipeline | ❌ Empty Stub |
| `backend/app/routers/amendments.py` | GET /v1/amendments/:id — Neo4j amendment history | ❌ Empty Stub |
| `backend/app/routers/compliance.py` | POST /v1/compliance/extract — obligation extraction | ❌ Empty Stub |
| `backend/app/routers/admin.py` | POST /v1/admin/ingest — trigger ingestion | ❌ Empty Stub |

### Backend — Core

| Module | Purpose | Status |
|---|---|---|
| `backend/app/main.py` | FastAPI app, CORS, lifespan, router wiring | ✅ Done |
| `backend/app/config.py` | Pydantic-settings configuration | ✅ Done (needs expansion) |
| `backend/app/database.py` | SQLAlchemy engine/session | ✅ Done |
| `backend/app/models/db_models.py` | Act, Section, Amendment ORM models | ✅ Done |
| `backend/app/models/schemas.py` | Pydantic v2 API schemas | ✅ Done (needs LangGraph schemas) |

### Configuration

| Module | Purpose | Status |
|---|---|---|
| `config.yaml` | **[NEW]** Pipeline toggles (reranker, neo4j, caching, etc.) | ❌ To Build |
| `.env` | Environment variables | ✅ Done (needs expansion) |
| `docker-compose.yml` | Service orchestration | ✅ Done (needs Qdrant + Neo4j) |

### Frontend

| Module | Purpose | Status |
|---|---|---|
| `frontend/` | Next.js 14 application | ❌ Empty shell |

---

## Detailed Timeline & Checklist

### Phase 0 — Infrastructure Expansion (Day 1)
- [x] Expand `docker-compose.yml` with Qdrant + Neo4j services
- [x] Create `config.yaml` with all pipeline toggle flags
- [x] Update `.env` with Qdrant URL, Neo4j URL, BGE model names, Qwen3-30B model name
- [x] Update `backend/requirements.txt` (add langgraph, qdrant-client, neo4j, FlagEmbedding)
- [x] Remove all deprecated files (FAISS, NetworkX, multi-LLM, old verification)
- [x] Create new packages (graph/, graph/nodes/, agents/)
- [x] Rewrite config.py and main.py for Enterprise architecture
- [x] Install new dependencies into venv
- [x] Pull `Qwen3-30B-A3B:q4_k_m` via Ollama
- [x] Verify all 3 Docker services are healthy

### Phase 1 — Ingestion Pipeline Rewrite (Days 2–4)
- [x] Implement `ingestion/hierarchical_chunker.py` (CHG-001)
  - [x] Parse Act→Chapter→Part→Section→Subsection hierarchy
  - [x] Attach rich metadata per chunk (CHG-002: act, chapter, section, title, year, jurisdiction)
  - [ ] Test with Companies Act 2013 (verify chunk boundaries)
- [x] Implement `ingestion/build_qdrant.py`
  - [x] Load BGE-M3 on CPU
  - [x] Create `legal_chunks` collection with cosine distance
  - [x] Embed chunks and upsert with metadata payloads
  - [ ] Test: verify vector count matches chunk count
- [x] Implement `ingestion/build_neo4j.py`
  - [x] Create constraint indexes on Act, Section, Authority, Penalty nodes
  - [x] Build CONTAINS, REFERENCES, ENFORCED_BY, IMPOSES edges
  - [ ] Test: Cypher MATCH query returns expected traversals
- [x] Modify `ingestion/run_ingestion.py` to target Qdrant + Neo4j
- [ ] Re-ingest all 3 acts into new stores
- [ ] Cross-store validation (PostgreSQL vs Qdrant vs Neo4j counts)

### Phase 2 — Retrieval Layer Replacement (Days 5–7)
- [x] Implement `backend/app/retrieval/qdrant_search.py`
  - [x] BGE-M3 query embedding
  - [x] Qdrant search with metadata filtering (CHG-004)
  - [x] Return top-20 results with chunk_id, text, score, metadata
- [x] Implement `backend/app/retrieval/neo4j_search.py`
  - [x] Cypher variable-length traversal (REFERENCES, AMENDS depth 1–3)
  - [x] Graph expansion for related sections (CHG-011)
- [x] Implement `backend/app/retrieval/reranker.py`
  - [x] Load BGE-Reranker-v2-m3 on CPU
  - [x] Cross-encode query × top-20 chunks
  - [x] Return top-6 reranked chunks
- [x] Add metadata filtering to `postgres_search.py` (CHG-004)
- [x] Adapt `rrf_merge.py` for new result schemas
- [x] Update `routers/search.py` to use new retrieval agents
- [x] Test: POST /v1/search returns results from Qdrant + PG + Neo4j

### Phase 3 — LangGraph Orchestration (Days 8–10)
- [x] Define `backend/app/graph/state.py` (TypedDict state)
- [x] Implement individual node functions:
  - [x] `nodes/intent.py` — Intent classification (CHG-003)
  - [x] `nodes/retrieval.py` — Async parallel retrieval (CHG-005)
  - [x] `nodes/fusion.py` — RRF fusion
  - [x] `nodes/rerank.py` — Cross-encoder filtering
  - [x] `nodes/reasoning.py` — Qwen3-30B LLM call with prompt routing (CHG-015)
  - [x] `nodes/verify.py` — Citation verification (set-diff)
  - [x] `nodes/format.py` — Output formatter with confidence score (CHG-008)
- [x] Wire `backend/app/graph/workflow.py` StateGraph
  - [x] Conditional edges for intent dispatch
  - [x] Conditional edge for citation retry loop (max 1 retry)
- [x] Test: Invoke graph with test query, verify full flow

### Phase 4 — Generation & Verification (Days 11–13)
- [x] Implement `backend/app/agents/reasoning.py`
  - [x] Ollama HTTP client for Qwen3-30B-A3B
  - [x] JSON output contract: `{answer, citations[], reasoning}`
  - [x] `num_ctx=8192`, `thinking=false`
- [x] Implement `backend/app/agents/citation_verification.py`
  - [x] `invalid = cited_ids - context_ids`
  - [x] `hallucination_detected = len(invalid) > 0`
  - [x] Enhanced text verification (CHG-009)
- [x] Implement query rewriting node (CHG-006)
- [x] Test: Citation verifier catches hallucinated IDs
- [x] Test: Retry loop fires exactly once on failure

### Phase 5 — API Routers (Days 14–16)
- [x] Implement `routers/qa.py` — POST /v1/qa → LangGraph invocation
- [x] Implement `routers/amendments.py` — GET /v1/amendments/:id → Neo4j temporal query
- [x] Implement `routers/compliance.py` — POST /v1/compliance/extract → Neo4j + LLM
- [x] Implement `routers/admin.py` — POST /v1/admin/ingest → async pipeline trigger
- [x] Wire all routers in `main.py`
- [x] Test: All endpoints return correct JSON contract
- [x] Test: Output contract includes `verified` boolean, citations array, metadata

### Phase 6 — Frontend (Days 17–21)
- [ ] Initialize Next.js 14 project in `frontend/`
- [ ] Build ChatGPT-style chat interface (dark mode, glassmorphism)
- [ ] Build `CitationCard` component (source section, act, relevance)
- [ ] Build `AmendmentDiffViewer` component (side-by-side diff)
- [ ] Build `ComplianceTable` component (obligations, penalties, deadlines)
- [ ] Build `AdminJobStatus` dashboard (ingestion progress)
- [ ] Responsive layout + micro-animations
- [ ] Connect all components to backend API

### Phase 7 — Polish & Optimization (Days 22–25)
- [ ] Implement confidence scoring (CHG-008)
- [ ] Implement retrieval caching with Redis/in-memory (CHG-007)
- [ ] Implement context optimization — trim irrelevant text (CHG-010)
- [ ] Add configurable pipeline toggles (CHG-016)
- [ ] Add chunk provenance tracking (CHG-014)
- [ ] End-to-end integration tests
- [ ] README update with architecture diagram + screenshots
- [ ] Demo recording

---

> **Total estimated effort:** 25 working days (~5 weeks)
> **Critical path:** Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 → Phase 6
> **Parallelizable:** Phase 6 (Frontend) can start after Phase 5 API stubs are defined
