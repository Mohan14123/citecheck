# Week 1–2: Infrastructure + Ingestion

**Done when:** Direct FAISS similarity search returns relevant sections from the terminal.

## Current State (as of 2026-06-19 15:30)

### ✅ COMPLETED

- **Phase 1** — Environment Bootstrap (.env, requirements.txt, venv, SpaCy model)
- **Phase 4** — Dual Parser (parse_pdf.py + parse_markdown.py)
- **Phase 5** — Hierarchy & Entity Extraction (440 sections, 10,565 entities from Companies Act)
- **Phase 6** — FAISS Index Build (886 chunks, 384-dim, IndexFlatIP)
- **Phase 7** — NetworkX Graph Build (452 nodes, 1004 edges, GraphML)
- **Phase 8** — Ingestion Orchestrator + Validation (72.57s end-to-end, PASS ✓)
- Parser unit tests (5/5 passing)
- Terminal FAISS search test: "loan to director" returns relevant sections

### 🔄 IN PROGRESS — Phase 2 & 3 (Previously Deferred)

These were deferred to after ingestion proved working. Now executing.

---

## Phase 2 — SQLAlchemy Models & Alembic Migrations

#### [NEW] `backend/app/config.py`

- Settings class using `pydantic-settings` loading from `.env`
- DATABASE_URL, OLLAMA_BASE_URL, model names, data paths

#### [NEW] `backend/app/database.py`

- SQLAlchemy engine, SessionLocal factory, `get_db()` dependency
- `Base = declarative_base()`

#### [MODIFY] `backend/app/models/db_models.py`

- `Act` model: id, name, year, ministry, status, source_url, created_at
- `Section` model: id, act_id (FK), parent_id (self-ref FK), number, title, full_text, effective_date, status, search_vector (TSVector)
- `Amendment` model: id, target_section_id (FK), amending_act_id (FK), change_type, previous_text, amended_text, effective_date

#### [MODIFY] `backend/app/models/schemas.py`

- Pydantic models: ActCreate, ActResponse, SectionCreate, SectionResponse, AmendmentCreate, AmendmentResponse
- Search request/response schemas, HealthResponse

#### [NEW] Alembic configuration

- `alembic init` in `backend/`
- Configure `alembic.ini` and `env.py` to use `DATABASE_URL`
- Generate initial migration from models
- Run `alembic upgrade head`

---

## Phase 3 — FastAPI App Bootstrap

#### [MODIFY] `backend/app/main.py`

- FastAPI app instance with CORS middleware
- Health check endpoint (`GET /health`)
- Lifespan handler to verify DB connection on startup
- Router includes (search router first, others stubbed)

---

## Phase 2.5 — Ingestion → PostgreSQL Bridge

#### [NEW] `ingestion/db_writer.py`

- Write Act + Section records to PostgreSQL from ingestion pipeline
- Single transaction commit with rollback on error

#### [MODIFY] `ingestion/run_ingestion.py`

- Add PostgreSQL write stage (Stage 3.5) between entity extraction and FAISS build
- Add `--skip-db` flag
- Update validation to check PostgreSQL row counts

---

## Pending (Future Phases)

- Ingest IT Act 2000
- Ingest Consumer Protection Act 2019
- Week 3: Search endpoint + Basic UI
- Week 4: Multi-LLM Q&A pipeline

---

## Verification Plan

### Automated Tests

1. `docker compose up -d` → verify PostgreSQL is reachable
2. `alembic upgrade head` → verify schema creates without errors
3. `uvicorn app.main:app --port 8000` → verify `GET /health` returns 200
4. Re-run ingestion → verify PostgreSQL row counts match sections
5. Terminal tsvector query test on PostgreSQL

### Manual Verification

- Inspect PostgreSQL tables for correct section data
- Verify FAISS index file exists and is non-empty
- Verify GraphML file loads and contains expected node/edge types
