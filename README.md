<div align="center">

# ⚖️ legAi — Legislative Intelligence Platform

**RAG system for Indian legislative analysis**

Built with LangGraph · FastAPI · Next.js · PostgreSQL · Qdrant · Neo4j

[![CI](https://github.com/Mohan14123/citecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/Mohan14123/citecheck/actions)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://python.org)
[![Next.js](https://img.shields.io/badge/Next.js-15-black.svg)](https://nextjs.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

---

## Overview

legAi ingests complex Indian legislation (Companies Act 2013, Consumer Protection Act 2019, IT Act 2000) and provides **citation-verified legal Q&A** through a hybrid retrieval pipeline that fuses **semantic search**, **keyword search**, and **knowledge graph traversal** — ensuring every factual claim traces back to a specific retrieved legal section.

### Key Capabilities

| Feature | Description |
|---|---|
| **Hybrid Search** | Qdrant vectors (BGE-M3) + PostgreSQL `tsvector` + Neo4j Cypher traversals |
| **Reciprocal Rank Fusion** | Merges 3 ranked result lists into unified ranking (k=60) |
| **Cross-Encoder Reranking** | BGE-Reranker-v2-m3 compresses 20 RRF results → top-6 context chunks |
| **Citation Verification** | Deterministic set-difference guardrail with quoted-text matching |
| **BYOK Multi-Provider** | Groq, xAI Grok, OpenAI, Ollama — zero vendor lock-in |
| **Document Analyzer** | Upload PDF/DOCX/TXT → auto-detect violations against legislation corpus |
| **Semantic Caching** | BGE-M3 embedding similarity (≥0.95) + TTL cache for LLM response reuse |

---

## Architecture

```mermaid
graph TB
    subgraph Frontend["Next.js Frontend"]
        UI[Chat UI] --> Settings[BYOK Settings]
        UI --> Analyzer[Document Analyzer]
        UI --> Admin[Admin Dashboard]
        UI --> Amendments[Amendment Diff Viewer]
    end

    subgraph API["FastAPI Backend"]
        QA["/v1/qa"] --> Pipeline
        AN["/v1/analyze"] --> AnalyzerPipeline
        SE["/v1/search"] --> Search
        AM["/v1/amendments"] --> AmendDB
        AD["/v1/admin/stats"] --> Stats
    end

    subgraph Pipeline["LangGraph Q&A Pipeline (8 Nodes)"]
        direction TB
        Intent["① Intent Classification"] --> QRewrite["② Query Rewriting"]
        QRewrite --> Retrieval["③ Parallel Retrieval"]
        Retrieval --> Fusion["④ RRF Fusion"]
        Fusion --> Rerank["⑤ Cross-Encoder Rerank"]
        Rerank --> Reasoning["⑥ LLM Reasoning"]
        Reasoning --> Verify["⑦ Citation Verification"]
        Verify -->|"PASS"| Format["⑧ Format Output"]
        Verify -->|"FAIL (retry ≤1)"| Reasoning
    end

    subgraph AnalyzerPipeline["LangGraph Analyzer Pipeline (6 Nodes)"]
        Extract["Extract"] --> HRetrieve["Hybrid Retrieve"]
        HRetrieve --> ARerank["Rerank"]
        ARerank --> Violations["Reason Violations"]
        Violations --> AVerify["Verify Citations"]
        AVerify --> AFormat["Format Report"]
    end

    subgraph Retrieval
        direction LR
        Qdrant["Qdrant\n(BGE-M3, 1024-dim)"]
        PG["PostgreSQL\n(tsvector + GIN)"]
        Neo4j["Neo4j\n(Cypher Traversals)"]
    end

    subgraph LLM["LLM Providers (BYOK)"]
        Groq["Groq (Free)"]
        Grok["xAI Grok"]
        OpenAI["OpenAI"]
        Ollama["Ollama (Local)"]
    end

    UI --> QA
    UI --> AN
    Reasoning --> LLM
    Violations --> LLM

    style Pipeline fill:#1a1a2e,color:#fff
    style AnalyzerPipeline fill:#16213e,color:#fff
    style Frontend fill:#0f3460,color:#fff
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| **Orchestration** | LangGraph StateGraph, LangChain |
| **Embeddings** | BGE-M3 (1024-dim, CPU) |
| **Reranking** | BGE-Reranker-v2-m3 (cross-encoder, GPU) |
| **NLP** | SpaCy `en_core_web_md` + 30 custom legal entity patterns |
| **Databases** | PostgreSQL 15, Qdrant v1.9.7, Neo4j 5.20 |
| **Frontend** | Next.js 15 (App Router), React, TypeScript, CSS Modules |
| **LLM Providers** | Groq, xAI Grok, OpenAI, Ollama (BYOK architecture) |
| **CI/CD** | GitHub Actions (Lint → Test → Build-Check), Ruff |
| **Infra** | Docker Compose (3 services with health checks) |

---

## Project Structure

```
legAi/
├── backend/
│   ├── app/
│   │   ├── agents/             # Reasoning + citation verification
│   │   │   ├── reasoning.py        # Intent-routed LLM prompts (QA/Compliance/Amendment)
│   │   │   └── citation_verification.py  # Deterministic set-diff guardrail
│   │   ├── graph/              # LangGraph pipelines
│   │   │   ├── workflow.py          # Q&A StateGraph (8 nodes)
│   │   │   ├── analyzer_workflow.py # Document analyzer StateGraph (6 nodes)
│   │   │   ├── state.py             # PipelineState TypedDict
│   │   │   └── nodes/               # Individual LangGraph nodes
│   │   │       ├── intent.py        # Keyword heuristics + LLM classification
│   │   │       ├── retrieval.py     # Parallel hybrid retrieval (asyncio)
│   │   │       ├── fusion.py        # RRF merge orchestration
│   │   │       ├── rerank.py        # Cross-encoder reranking
│   │   │       ├── reasoning.py     # LLM generation node
│   │   │       ├── verify.py        # Conditional retry edge logic
│   │   │       └── format.py        # Multi-signal confidence scoring
│   │   ├── llm/
│   │   │   └── llm_client.py       # Unified BYOK multi-provider client
│   │   ├── retrieval/           # Search agents
│   │   │   ├── qdrant_search.py     # Semantic search (BGE-M3)
│   │   │   ├── postgres_search.py   # Keyword search (tsvector)
│   │   │   ├── neo4j_search.py      # Structural search (Cypher)
│   │   │   ├── reranker.py          # BGE-Reranker-v2-m3 cross-encoder
│   │   │   └── rrf_merge.py         # Reciprocal Rank Fusion
│   │   ├── routers/             # FastAPI endpoints
│   │   │   ├── qa.py, search.py, analyze.py
│   │   │   ├── amendments.py, compliance.py
│   │   │   └── admin.py             # Stats, cache, ingestion controls
│   │   ├── models/              # DB models + Pydantic schemas
│   │   ├── cache.py             # Semantic response cache (BGE-M3)
│   │   ├── config.py            # Settings from .env + config.yaml
│   │   ├── database.py          # SQLAlchemy engine + session
│   │   └── main.py              # FastAPI app + lifespan + CORS
│   └── tests/                   # 12 test suites, 120 tests
├── frontend/
│   └── src/
│       ├── app/                 # Next.js App Router pages
│       │   ├── page.tsx             # Chat UI (home)
│       │   ├── analyze/             # Document upload + violation analyzer
│       │   ├── admin/               # System stats + ingestion controls
│       │   └── amendments/          # Amendment diff viewer
│       └── components/          # Reusable UI components
│           ├── ChatLayout.tsx       # Sidebar + main content shell
│           ├── MessageBubble.tsx    # Markdown + citations + confidence bar
│           ├── CitationBadge.tsx    # Expandable citation popover
│           ├── SettingsPanel.tsx    # BYOK provider + API key config
│           ├── ChatInput.tsx        # Message input with submit
│           ├── DiffViewer.tsx       # Amendment before/after diff
│           └── ToastProvider.tsx    # Global notification system
├── ingestion/                   # 8-stage document processing pipeline
│   ├── run_ingestion.py             # Orchestrator (parse → chunk → index)
│   ├── parse_pdf.py, parse_markdown.py  # Dual-parser
│   ├── extract_hierarchy.py         # Chapter/Part/Section extraction
│   ├── extract_entities.py          # SpaCy NER + 30 legal patterns
│   ├── hierarchical_chunker.py      # Structure-aware chunking
│   ├── build_qdrant.py              # BGE-M3 embedding + Qdrant upsert
│   └── build_neo4j.py               # Cypher graph construction
├── data/                        # Legislative source documents
├── config.yaml                  # 15+ pipeline feature toggles
├── docker-compose.yml           # PostgreSQL + Qdrant + Neo4j
└── .github/workflows/ci.yml    # 3-job CI pipeline
```

---

## Getting Started

### Prerequisites
- [Docker & Docker Compose](https://docs.docker.com/get-docker/)
- [Python 3.12+](https://www.python.org/)
- [Node.js 18+](https://nodejs.org/)

### Quick Start

```bash
# 1. Clone and start infrastructure
git clone https://github.com/Mohan14123/citecheck.git
cd citecheck
docker-compose up -d

# 2. Backend setup
python -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

# 3. Run database migrations
cd backend && alembic upgrade head && cd ..

# 4. Ingest sample legislation
python ingestion/run_ingestion.py \
    --file data/it_act_2000.md \
    --act-id it_act_2000 \
    --act-name "Information Technology Act, 2000" \
    --year 2000

# 5. Start the backend
uvicorn backend.app.main:app --reload

# 6. Start the frontend (new terminal)
cd frontend && npm install && npm run dev
```

Open **http://localhost:3000** and configure your LLM provider via the ⚙ Settings panel.

> **Recommended:** Use a free [Groq API key](https://console.groq.com/) for fast, zero-cost inference.

---

## Pipeline Configuration

All pipeline behavior is controlled via [`config.yaml`](config.yaml) — **15+ toggles** for experimentation without code changes:

```yaml
retrieval:
  enable_qdrant: true        # Semantic search
  enable_postgres_fts: true  # Keyword search
  enable_neo4j: true         # Structural search
  parallel_retrieval: true   # Concurrent execution

reranking:
  enable_reranker: true      # Cross-encoder
  rrf_top_n: 20              # After RRF fusion
  rerank_top_n: 6            # Final context window

citation:
  enable_citation_verification: true
  enable_text_verification: true  # Quoted text matching
  max_retries: 1                  # LLM retry on failure
```

---

## Testing

```bash
# Run all 120 tests (mocked external dependencies)
python -m pytest backend/tests/ -v

# Lint
ruff check backend/ ingestion/
ruff format --check backend/ ingestion/
```

The test suite covers: state validation, intent classification, RRF fusion, cross-encoder reranking, citation verification, LLM reasoning, workflow compilation, and confidence scoring — all without requiring Docker or live services.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v1/qa` | Legal Q&A with citation-verified answers |
| `POST` | `/v1/search` | Hybrid search across all 3 data stores |
| `POST` | `/v1/analyze` | Analyze text against legislation |
| `POST` | `/v1/analyze/upload` | Upload PDF/DOCX/TXT for analysis |
| `GET` | `/v1/amendments/{section_id}` | Get amendment history |
| `POST` | `/v1/compliance` | Compliance obligation extraction |
| `GET` | `/v1/admin/stats` | System metrics (DB, Qdrant, Neo4j, cache) |
| `POST` | `/v1/admin/cache/clear` | Clear semantic cache |
| `GET` | `/health` | Component health check |
| `POST` | `/v1/test-llm` | Test LLM provider connection |

---

## License

This project is licensed under the terms specified in the [LICENSE](LICENSE) file.
