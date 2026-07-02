# Legislative Intelligence Platform — Full Implementation Plan

> **Project:** Intelligence layer over Indian legislation PDFs  
> **Hardware:** 4–6 GB VRAM + 16 GB RAM  
> **Timeline:** 6 weeks, solo developer  
> **Stack:** Qwen3-8B + Qwen3-1.7B × 3 · FAISS + PostgreSQL + NetworkX · FastAPI + Next.js

---

## System Architecture

```mermaid
graph TB
    subgraph Frontend["🖥️ Frontend (Next.js)"]
        UI_Search["Search Page"]
        UI_QA["Q&A Page"]
        UI_Amend["Amendment Timeline"]
        UI_Admin["Admin / Ingest"]
    end

    subgraph API["⚡ FastAPI Backend"]
        Router_Search["POST /v1/search"]
        Router_QA["POST /v1/qa"]
        Router_Amend["GET /v1/amendments/:id"]
        Router_Compliance["POST /v1/compliance/extract"]
        Router_Admin["POST /v1/admin/ingest"]
        Health["GET /health"]
    end

    subgraph Pipeline["🔄 Multi-LLM Pipeline"]
        RRF["RRF Merge"]
        CitCheck["Citation Verifier<br/>(Python set-diff)"]
        MainLLM["Main LLM<br/>Qwen3-8B"]
        CheckLLM1["Check LLM 1<br/>Qwen3-1.7B"]
        CheckLLM2["Check LLM 2<br/>Qwen3-1.7B"]
        AuthLLM["Auth LLM<br/>Qwen3-1.7B"]
        Translate["IndicTrans2<br/>600M CPU"]
    end

    subgraph Retrieval["🔍 Hybrid Retrieval"]
        FAISS["FAISS IndexFlatIP<br/>384-dim vectors"]
        PG_FTS["PostgreSQL tsvector<br/>Keyword Search"]
        NX_Trav["NetworkX Traversal<br/>Graph Edges"]
    end

    subgraph Storage["💾 Storage Layer"]
        PG[("PostgreSQL<br/>acts, sections,<br/>amendments")]
        FAISS_File[("faiss_index.bin<br/>+ chunk_metadata.db")]
        Graph_File[("legal_graph.graphml")]
    end

    subgraph Ingestion["📥 Ingestion Pipeline"]
        Parser["Dual Parser<br/>PDF + Markdown"]
        Hierarchy["Hierarchy Extractor<br/>Regex + em-dash"]
        EntityNER["Entity Extractor<br/>SpaCy + EntityRuler"]
        BuildFAISS["FAISS Builder<br/>all-MiniLM-L6-v2"]
        BuildGraph["Graph Builder<br/>NetworkX"]
        DBWriter["DB Writer<br/>SQLAlchemy"]
        Orchestrator["run_ingestion.py"]
    end

    UI_Search --> Router_Search
    UI_QA --> Router_QA
    UI_Amend --> Router_Amend
    UI_Admin --> Router_Admin

    Router_Search --> FAISS
    Router_Search --> PG_FTS
    Router_Search --> NX_Trav
    FAISS --> RRF
    PG_FTS --> RRF
    NX_Trav --> RRF

    Router_QA --> RRF
    RRF --> MainLLM
    MainLLM --> CitCheck
    CitCheck --> CheckLLM1
    CheckLLM1 --> CheckLLM2
    CheckLLM2 --> AuthLLM
    AuthLLM --> Translate

    FAISS --> FAISS_File
    PG_FTS --> PG
    NX_Trav --> Graph_File

    Orchestrator --> Parser
    Parser --> Hierarchy
    Hierarchy --> EntityNER
    EntityNER --> DBWriter
    EntityNER --> BuildFAISS
    EntityNER --> BuildGraph
    DBWriter --> PG
    BuildFAISS --> FAISS_File
    BuildGraph --> Graph_File
```

---

## Ingestion Pipeline Workflow

```mermaid
flowchart LR
    PDF["📄 PDF / Markdown<br/>Source File"] --> Parse

    subgraph Stage1["Stage 1: Parse"]
        Parse["parse_pdf.py<br/>parse_markdown.py"]
    end

    Parse --> |"Raw Text<br/>~1.2M chars"| Hier

    subgraph Stage2["Stage 2: Hierarchy"]
        Hier["extract_hierarchy.py<br/>em-dash pattern matching"]
    end

    Hier --> |"440 SectionData<br/>objects"| Entity

    subgraph Stage3["Stage 3: Entities"]
        Entity["extract_entities.py<br/>SpaCy + 30 patterns"]
    end

    Entity --> |"10,565 entities<br/>+ cross-refs"| Parallel

    subgraph Parallel["Stage 4-6: Parallel Writes"]
        direction TB
        DB["db_writer.py<br/>→ PostgreSQL"]
        FI["build_faiss.py<br/>→ FAISS Index"]
        GR["build_graph.py<br/>→ GraphML"]
    end

    Parallel --> Valid

    subgraph Stage7["Stage 7: Validate"]
        Valid["Cross-store count<br/>consistency check"]
    end

    Valid --> |"PASS ✓ / FAIL ✗"| Done["📊 Stats JSON"]
```

---

## Multi-LLM Q&A Pipeline

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant F as FAISS
    participant PG as PostgreSQL
    participant NX as NetworkX
    participant RRF as RRF Merge
    participant M as Main LLM<br/>Qwen3-8B
    participant CV as Citation Verifier
    participant C1 as Check LLM 1
    participant C2 as Check LLM 2
    participant A as Auth LLM
    participant T as IndicTrans2

    U->>API: POST /v1/qa {question, language}
    
    par Hybrid Retrieval
        API->>F: Semantic search (top 20)
        API->>PG: tsvector keyword search
        API->>NX: Graph traversal
    end

    F-->>RRF: Ranked chunks
    PG-->>RRF: Ranked sections
    NX-->>RRF: Related sections
    RRF-->>API: Top 5 merged chunks

    API->>M: Context + Question → JSON
    M-->>API: {answer, citations[], confidence}
    
    API->>CV: Set-diff check (cited IDs ⊆ retrieved IDs?)
    
    alt Citations invalid
        CV-->>API: hallucination_detected = true
        API->>M: Retry with stricter prompt
        M-->>API: {answer, citations[]}
    end

    API->>C1: Score logical consistency (0-1)
    C1-->>API: score = 0.91

    API->>C2: Score query relevance (0-1)
    C2-->>API: score = 0.87

    alt Either score < 0.7
        API->>M: Re-run Main LLM
    end

    API->>A: Hallucination scan
    A-->>API: no unsupported claims

    opt Non-English requested
        API->>T: Translate to target language
        T-->>API: Translated answer
    end

    API-->>U: {answer, citations, confidence, scores, verified}
```

---

## Database Schema (ER Diagram)

```mermaid
erDiagram
    ACTS {
        varchar id PK "e.g. companies_act_2013"
        text name "Companies Act 2013"
        integer year "2013"
        text ministry "Ministry of Corporate Affairs"
        varchar status "active"
        text source_url
        timestamp created_at
    }

    SECTIONS {
        varchar id PK "sec_companies_act_2013_185_0"
        varchar act_id FK "→ acts.id"
        varchar parent_id FK "→ sections.id (self-ref)"
        varchar number "185"
        text title "Loan to directors, etc."
        text full_text "Full section body..."
        date effective_date
        varchar status "active"
        tsvector search_vector "Auto-updated trigger"
    }

    AMENDMENTS {
        varchar id PK
        varchar target_section_id FK "→ sections.id"
        varchar amending_act_id FK "→ acts.id"
        varchar change_type "substitution|insertion|deletion|addition"
        text previous_text
        text amended_text
        date effective_date
    }

    ACTS ||--o{ SECTIONS : "CONTAINS"
    SECTIONS ||--o| SECTIONS : "parent_id (self-ref)"
    SECTIONS ||--o{ AMENDMENTS : "target"
    ACTS ||--o{ AMENDMENTS : "amending_act"
```

---

## NetworkX Knowledge Graph Structure

```mermaid
graph LR
    subgraph Nodes
        A["🏛️ Act<br/>Companies Act 2013"]
        S1["📄 Section 185<br/>Loan to directors"]
        S2["📄 Section 186<br/>Loan and investment"]
        S3["📄 Section 197<br/>Managerial remuneration"]
        Auth1["👤 Central Government"]
        Auth2["👤 Registrar of Companies"]
        Auth3["👤 NCLT"]
    end

    A -->|CONTAINS| S1
    A -->|CONTAINS| S2
    A -->|CONTAINS| S3
    S1 -->|REFERENCES| S2
    S2 -->|REFERENCES| S3
    S1 -->|ENFORCED_BY| Auth1
    S2 -->|ENFORCED_BY| Auth2
    S3 -->|ENFORCED_BY| Auth3

    style A fill:#4a90d9,color:#fff
    style S1 fill:#50c878,color:#fff
    style S2 fill:#50c878,color:#fff
    style S3 fill:#50c878,color:#fff
    style Auth1 fill:#ff6b6b,color:#fff
    style Auth2 fill:#ff6b6b,color:#fff
    style Auth3 fill:#ff6b6b,color:#fff
```

---

## Week-by-Week Timeline

```mermaid
gantt
    title Legislative Intelligence Platform — 6-Week Build
    dateFormat  YYYY-MM-DD
    axisFormat  %b %d

    section Week 1-2: Infra + Ingestion
    Phase 1 - Env Bootstrap           :done, p1, 2026-06-18, 1d
    Phase 4 - Dual Parser              :done, p4, 2026-06-19, 1d
    Phase 5 - Hierarchy + Entity       :done, p5, 2026-06-19, 1d
    Phase 6 - FAISS Index              :done, p6, 2026-06-19, 1d
    Phase 7 - NetworkX Graph           :done, p7, 2026-06-19, 1d
    Phase 8 - Orchestrator             :done, p8, 2026-06-19, 1d
    Phase 2 - SQLAlchemy + Alembic     :active, p2, 2026-06-19, 1d
    Phase 3 - FastAPI Bootstrap        :active, p3, 2026-06-19, 1d
    Ingest IT Act + Consumer Act       :p9, 2026-06-20, 2d

    section Week 3: Search + UI
    FAISS retrieval agent              :w3a, 2026-06-23, 1d
    PostgreSQL tsvector agent          :w3b, 2026-06-23, 1d
    NetworkX graph traversal agent     :w3c, 2026-06-24, 1d
    RRF merge + POST /v1/search        :w3d, 2026-06-24, 1d
    Next.js frontend - search page     :w3e, 2026-06-25, 2d

    section Week 4: Multi-LLM Q&A
    Main LLM integration (Ollama)      :w4a, 2026-06-30, 1d
    Citation verifier (set-diff)       :w4b, 2026-06-30, 1d
    Check LLM 1 + 2 scoring           :w4c, 2026-07-01, 1d
    Auth LLM hallucination scan        :w4d, 2026-07-01, 1d
    POST /v1/qa endpoint               :w4e, 2026-07-02, 1d
    Q&A frontend page                  :w4f, 2026-07-02, 2d

    section Week 5: Graph + Compliance
    AMENDS edges + amendment API       :w5a, 2026-07-07, 2d
    Compliance extraction endpoint     :w5b, 2026-07-09, 1d
    IndicTrans2 translation            :w5c, 2026-07-10, 1d
    Amendment diff view frontend       :w5d, 2026-07-10, 1d

    section Week 6: Polish + Demo
    Admin page (upload + jobs)         :w6a, 2026-07-14, 1d
    Error/loading/empty states         :w6b, 2026-07-15, 1d
    JWT auth                           :w6c, 2026-07-16, 1d
    README + architecture diagram      :w6d, 2026-07-17, 1d
    Demo script + recording            :w6e, 2026-07-18, 1d
```

---

## Phase-by-Phase Detailed Plan

### ✅ Phase 1 — Environment Bootstrap (COMPLETED)
- `.env` with DATABASE_URL, OLLAMA_BASE_URL, model names
- `requirements.txt` with all dependencies
- Virtual environment with all packages installed
- SpaCy `en_core_web_md` model (33.5 MB, CPU)

### ✅ Phase 4 — Dual Parser (COMPLETED)

| File | Purpose | Output |
|---|---|---|
| [parse_pdf.py](file:///home/mohan/Documents/Projects/legAi/ingestion/parse_pdf.py) | pdfminer.six + EasyOCR fallback | Raw text string |
| [parse_markdown.py](file:///home/mohan/Documents/Projects/legAi/ingestion/parse_markdown.py) | Strip Markdown, preserve structure | Raw text string |

### ✅ Phase 5 — Hierarchy & Entity Extraction (COMPLETED)

| File | Purpose | Output |
|---|---|---|
| [extract_hierarchy.py](file:///home/mohan/Documents/Projects/legAi/ingestion/extract_hierarchy.py) | Em-dash pattern matching, footnote filtering | `list[SectionData]` — 440 sections |
| [extract_entities.py](file:///home/mohan/Documents/Projects/legAi/ingestion/extract_entities.py) | SpaCy + 30 EntityRuler patterns | `list[LegalEntity]` — 10,565 entities |

**Entity breakdown:** OBLIGATION: 3092 · PENALTY: 148 · AUTHORITY: ~500+ · CROSS_REF: 623+

### ✅ Phase 6 — FAISS Index Build (COMPLETED)

| File | Purpose | Output |
|---|---|---|
| [build_faiss.py](file:///home/mohan/Documents/Projects/legAi/ingestion/build_faiss.py) | Chunk → embed → index → persist | `faiss_index.bin` (886 chunks, 384-dim) + `chunk_metadata.db` |

### ✅ Phase 7 — NetworkX Graph Build (COMPLETED)

| File | Purpose | Output |
|---|---|---|
| [build_graph.py](file:///home/mohan/Documents/Projects/legAi/ingestion/build_graph.py) | Typed nodes + edges, GraphML persist | `legal_graph.graphml` (452 nodes, 1004 edges) |

### ✅ Phase 8 — Ingestion Orchestrator (COMPLETED)

| File | Purpose | Output |
|---|---|---|
| [run_ingestion.py](file:///home/mohan/Documents/Projects/legAi/ingestion/run_ingestion.py) | CLI orchestrator, cross-store validation | Stats JSON, PASS/FAIL report |

---

### 🔄 Phase 2 — SQLAlchemy Models & Alembic Migrations (NOW)

#### [NEW] `backend/app/config.py`
- `Settings(BaseSettings)` with all env vars
- `@lru_cache` singleton

#### [NEW] `backend/app/database.py`
- `engine = create_engine(settings.DATABASE_URL)`
- `SessionLocal = sessionmaker(bind=engine)`
- `get_db()` FastAPI dependency

#### [MODIFY] `backend/app/models/db_models.py`
Three SQLAlchemy ORM models: `Act`, `Section`, `Amendment`
- TSVector column with auto-update trigger on `sections`
- Self-referential FK on `sections.parent_id`

#### [MODIFY] `backend/app/models/schemas.py`
- Pydantic v2 models for API I/O
- `ActCreate/Response`, `SectionCreate/Response`, `AmendmentCreate/Response`
- `SearchRequest`, `SearchResult`, `SearchResponse`, `HealthResponse`

#### [NEW] Alembic setup in `backend/`
- `alembic init`, configure env.py for SQLAlchemy Base
- Auto-generate migration, `alembic upgrade head`

---

### 🔄 Phase 3 — FastAPI App Bootstrap (NOW)

#### [MODIFY] `backend/app/main.py`
- FastAPI app with CORS, lifespan handler
- `GET /health` — DB + FAISS + Graph status
- Router includes (search stub for now)

---

### 🔄 Phase 2.5 — Ingestion → PostgreSQL Bridge (NOW)

#### [NEW] `ingestion/db_writer.py`
- `write_to_postgres(sections, act_id, act_name, year)`
- Bulk-insert Act + Sections in single transaction

#### [MODIFY] `ingestion/run_ingestion.py`
- New Stage 3.5: PostgreSQL writes
- `--skip-db` flag, updated validation

---

### 📋 Week 3 — Search Endpoint + Basic UI (NEXT)

#### [MODIFY] `backend/app/retrieval/faiss_search.py`
- Load FAISS index + SQLite metadata
- `search(query, top_k) → list[SearchResult]`

#### [MODIFY] `backend/app/retrieval/postgres_search.py`
- tsvector `ts_rank` search against sections table
- `search(query, top_k) → list[SearchResult]`

#### [MODIFY] `backend/app/retrieval/graph_search.py`
- Load GraphML, traverse REFERENCES/ENFORCED_BY edges
- `search(query, section_ids) → list[SearchResult]`

#### [MODIFY] `backend/app/retrieval/rrf_merge.py`
- RRF implementation (20 lines, no library)
- `merge(ranked_lists, k=60) → sorted scores`

#### [MODIFY] `backend/app/routers/search.py`
- `POST /v1/search` — orchestrate all 3 retrievers + RRF

#### [NEW] `frontend/` — Next.js search page
- Query input, results cards with section number, title, relevance score
- Dark mode, smooth animations

---

### 📋 Week 4 — Multi-LLM Q&A Pipeline

#### [MODIFY] `backend/app/llm/main_llm.py`
- Ollama HTTP client for Qwen3-8B
- JSON output contract: `{answer, citations[], confidence}`

#### [MODIFY] `backend/app/verification/citation_check.py`
- `CitationVerificationAgent.verify()` — set-diff check

#### [MODIFY] `backend/app/llm/check_llm.py`
- Score logical consistency (0–1) and query relevance (0–1)

#### [MODIFY] `backend/app/llm/auth_llm.py`
- Hallucination detection system prompt

#### [MODIFY] `backend/app/pipeline.py`
- Full sequential pipeline: Retrieval → Main → CitCheck → Check1 → Check2 → Auth → Translate

#### [MODIFY] `backend/app/routers/qa.py`
- `POST /v1/qa` — full pipeline endpoint

---

### 📋 Week 5 — Graph + Compliance + Translation

#### [MODIFY] `backend/app/routers/amendments.py`
- `GET /v1/amendments/{section_id}` — timeline with diff text

#### [MODIFY] `backend/app/routers/compliance.py`
- `POST /v1/compliance/extract` — obligations, penalties for entity type

#### [MODIFY] `backend/app/llm/translate.py`
- IndicTrans2 wrapper — English → Hindi (first target)

#### Ingest IT Act 2000 + Consumer Protection Act 2019

---

### 📋 Week 6 — Polish + Demo

- Admin page: PDF upload + job status
- Error/loading/empty states in frontend
- Basic JWT auth
- README with architecture diagram + screenshots
- 5-minute demo script

---

## Verification Plan

### Phase 2/3 (Current)
1. `docker compose up -d` → PostgreSQL reachable on port 5432
2. `alembic upgrade head` → tables created without errors
3. `uvicorn backend.app.main:app --port 8000` → `GET /health` returns 200
4. Re-run ingestion with `--skip-db=false` → PostgreSQL rows match section counts
5. `psql` query to verify tsvector search works

### Week 3
- `POST /v1/search` with "loan to director" → returns ranked Companies Act sections
- FAISS + tsvector + graph results all merge correctly via RRF

### Week 4
- `POST /v1/qa` → full pipeline returns verified answer with citations
- Citation verifier catches hallucinated section IDs
- Check LLM scores are > 0.7

### Week 5–6
- Amendment timeline renders diff view
- IndicTrans2 returns Hindi translation
- Admin upload triggers ingestion pipeline
