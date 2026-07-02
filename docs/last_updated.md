# Context Fallback & Chronological Log

This file ensures state recovery if the LLM's context window is truncated due to token limits. **Agents must append new events to this file** to maintain a continuous history of the project state.

## Log

### [2026-06-18 18:22:00] Initialized Context Tracking
- Created `.agent` directory to hold system prompts and fallback context.
- Populated `.agent/prompt.md` with full project architecture, LLM constraints, and tech stack derived from `docs/info.md`.
- Added strict rule requiring agents to read all `.md` files in `.agent/` before running tasks.

### [2026-06-18 18:18:00] Repository Structure Setup
- Created full project structure (`backend/`, `frontend/`, `ingestion/`, `data/`).
- Populated baseline configuration files:
  - `docker-compose.yml` (PostgreSQL)
  - `backend/requirements.txt` (FastAPI, FAISS, NetworkX, SpaCy, etc.)
  - `.env.example`

### [2026-06-18 18:13:00] Model Provisioning
- Pulled `qwen3:8b-q4_k_m` and `qwen3:1.7b-q4_k_m` local models via Ollama.

### [2026-06-18 18:05:00] Project Initialization
- Read initial prompt (`docs/info.md`).
- Extracted strict execution rules to `rules.md`.
- Mapped required technical skills to `skills.md`.
- Initialized `progress.json` and `completed.md`.

### [2026-06-18 18:32:00] Data Download Script
- Created `ingestion/download_acts.py` to fetch the Companies Act 2013, IT Act 2000, and Consumer Protection Act 2019 PDFs.
- Included SSL verification bypass (`verify=False`) to handle Indian government website certificates.

### [2026-06-18 18:38:00] Mock PDF Generation
- Government WAFs blocked direct PDF downloads with a 403 Forbidden.
- Created and executed `ingestion/generate_mock_pdfs.py` using `fpdf` to generate valid PDF files containing mock textual structures (Chapter, Part, Section) to unblock the ingestion pipeline testing.

### [2026-06-19 10:00:00] Phase 1 — Environment Bootstrap
- Created `.env` from `.env.example` with working defaults.
- Updated `backend/requirements.txt` (added python-dotenv, httpx, pydantic-settings, relaxed version pins).
- Installed all dependencies into existing `venv/`.
- Downloaded SpaCy `en_core_web_md` model (33.5 MB, zero VRAM, CPU only).

### [2026-06-19 10:05:00] Phase 4 — Dual Parser
- Implemented `ingestion/parse_pdf.py` — pdfminer.six primary + EasyOCR fallback for scanned PDFs.
- Implemented `ingestion/parse_markdown.py` — strips Markdown formatting, preserves structural markers.
- Tested on Companies Act 2013 Markdown: 1,247,710 chars, 21,249 lines.

### [2026-06-19 10:08:00] Phase 5 — Hierarchy & Entity Extraction
- Implemented `ingestion/extract_hierarchy.py` with em-dash pattern matching to distinguish real sections from footnotes.
- Implemented `ingestion/extract_entities.py` with 30 custom EntityRuler patterns (OBLIGATION, PENALTY, AUTHORITY, CROSS_REF).
- Companies Act: 440 sections extracted, 10,565 entities.

### [2026-06-19 10:10:00] Phase 6 — FAISS Index Build
- Implemented `ingestion/build_faiss.py` — all-MiniLM-L6-v2 on CPU, IndexFlatIP, SQLite metadata.
- 886 chunks from 440 sections, 384-dim vectors.
- Terminal search test: "loan to director" returns relevant sections.

### [2026-06-19 10:12:00] Phase 7 — NetworkX Graph Build
- Implemented `ingestion/build_graph.py` — 452 nodes (Act + Section + Authority), 1004 edges (CONTAINS + ENFORCED_BY + REFERENCES).
- Persisted as GraphML.

### [2026-06-19 10:13:00] Phase 8 — Orchestrator & Validation
- Implemented `ingestion/run_ingestion.py` — full pipeline CLI with cross-store validation.
- Companies Act 2013 end-to-end: 72.57s, validation PASS ✓.

### [2026-06-19 10:48:00] Parser Tests
- Installed `pytest`.
- Created `ingestion/tests/test_parsers.py` with mock-based tests for `parse_pdf.py` (both text and OCR branches) and string manipulation tests for `parse_markdown.py`.
- All 5 tests passed successfully. Session ended.

### [2026-06-19 15:30:00] Phase 2 & 3 Planning
- Read all `.agent/` context files (info.md, implementation_plan.md, last_updated.md, prompt.md, rules.md, skills.md).
- Assessed current state: Phases 1, 4-8 complete. All backend stubs are 0-byte empty files.
- Created implementation plan for Phase 2 (SQLAlchemy/Alembic) + Phase 3 (FastAPI bootstrap).
- Plan includes: config.py, database.py, db_models.py, schemas.py, Alembic setup, main.py, and ingestion→PostgreSQL bridge (db_writer.py).
- Updated `.agent/implementation_plan.md` with current completed/pending status.
- Awaiting user approval to execute.

### [2026-06-19 15:43:00] Phase 2 — SQLAlchemy Models & Alembic Migrations
- Started PostgreSQL container via `docker compose up -d` (postgres:15 image pulled, 17.7s).
- Created all `__init__.py` package files for backend.app modules.
- Implemented `backend/app/config.py` — pydantic-settings with lru_cache singleton.
- Implemented `backend/app/database.py` — engine, SessionLocal, get_db dependency.
- Implemented `backend/app/models/db_models.py` — Act, Section, Amendment ORM models with TSVector + GIN index.
- Implemented `backend/app/models/schemas.py` — Pydantic v2 schemas for all API endpoints.
- Initialized Alembic in `backend/`, configured env.py to import Base.metadata.
- Auto-generated migration: detected acts, sections, amendments tables + all indexes.
- Ran `alembic upgrade head` — tables created in PostgreSQL.
- Created tsvector auto-update trigger on sections table via raw SQL.
- Verified tables: ['alembic_version', 'acts', 'sections', 'amendments'].

### [2026-06-19 15:47:00] Phase 3 — FastAPI Bootstrap
- Implemented `backend/app/main.py` — FastAPI app with CORS, lifespan handler, health check.
- Tested: `GET /health` returns `{"status": "healthy", "database": "healthy", "faiss_index": "healthy", "graph": "healthy"}`.

### [2026-06-19 15:49:00] Phase 2.5 — Ingestion → PostgreSQL Bridge
- Created `ingestion/db_writer.py` — upsert Act + Sections, single transaction, rollback on error.
- Updated `ingestion/run_ingestion.py` — Stage 3.5 PostgreSQL write, `--skip-db` flag, validation includes PostgreSQL counts.
- Fixed pdfminer.six import error (force reinstall resolved stale version conflict).
- Re-ran full pipeline: Companies Act 2013 → 440 sections to PostgreSQL, 886 FAISS chunks, 441 graph nodes, Validation PASS ✓.
- PostgreSQL tsvector search verified: `loan & director` returns relevant sections.

### [2026-06-20 22:50:00] Architecture Migration Planning
- Replaced "Student Edition" constraints with the **Enterprise RAG Target Architecture**.
- Rewrote `.agent/prompt.md`, `.agent/rules.md`, `.agent/skills.md`, and `.agent/info.md` to formally adopt: LangGraph, Qdrant, Neo4j, Qwen3-30B, BGE-M3, BGE-Reranker, and deterministic Citation Verification.
- Added a specific rule requiring modular configuration (e.g., config file toggles) to manually filter or bypass functions.
- Created `.agent/workflow.md` to explicitly map out the LangGraph nodes, intent routing, and the cyclic citation verification retry loop.
