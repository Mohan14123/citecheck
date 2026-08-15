# Legislative Intelligence Platform — Gap Analysis & Improvement Roadmap

> **Audit Date:** 2026-08-03  
> **Scope:** All 14 files in `/docs`, cross-referenced against actual codebase state  
> **Method:** Compared documented plans (`plan.md`, `workflow.md`, `finally_changes.md`, `future.md`) against every file actually present in `backend/`, `frontend/`, and `ingestion/`

---

## Executive Summary

The backend orchestration core (LangGraph pipeline, hybrid retrieval, citation verification) is **largely built**. However, there are significant gaps in three areas:

| Area            | Completion | Critical Gaps                                                                                             |
| --------------- | ---------- | --------------------------------------------------------------------------------------------------------- |
| **Backend**     | ~75%       | Compliance/Amendments routers are stubs; no streaming; no caching backend                                 |
| **Frontend**    | ~40%       | Basic chat works, but analyze/admin/amendments pages are thin; no mobile responsiveness; no SSE streaming |
| **AI Pipeline** | ~80%       | Core RAG flow works, but no data re-ingestion verified; no multi-turn memory; no confidence calibration   |

---

## 🔴 What Is MISSING (Not Built At All)

### Backend

| Gap                                                 | Documented In                                                                          | Actual State                                                                                                                                       | Impact                                                    |
| --------------------------------------------------- | -------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| **Compliance Router** — real Neo4j + LLM extraction | [plan.md](file:///home/mohan/Documents/Projects/legAi/docs/plan.md) Phase 5            | [compliance.py](file:///home/mohan/Documents/Projects/legAi/backend/app/routers/compliance.py) returns **hardcoded mock data** (line 31–42)        | Users get fake compliance results                         |
| **Amendments Router** — Neo4j temporal traversal    | [plan.md](file:///home/mohan/Documents/Projects/legAi/docs/plan.md) Phase 5            | [amendments.py](file:///home/mohan/Documents/Projects/legAi/backend/app/routers/amendments.py) queries only **PostgreSQL**, not Neo4j AMENDS edges | No graph-based amendment chain                            |
| **Case Bundles Backend**                            | [future.md (root)](file:///home/mohan/Documents/Projects/legAi/future.md)              | No models, no endpoints, no `bundle_chunks` Qdrant collection                                                                                      | Frontend "Case Bundles" feature is stateless              |
| **SSE/Streaming Responses**                         | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md) FUT-002 | **COMPLETED:** `/v1/qa/stream` implemented with SSE                                                                                                | Users see real-time updates                               |
| **Redis/Valkey Caching Layer**                      | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md) FUT-007 | [cache.py](file:///home/mohan/Documents/Projects/legAi/backend/app/cache.py) exists but uses **in-memory dict** (no Redis)                         | Cache is lost on restart; no shared state                 |

| **Multi-turn Conversation Memory**                  | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md) FUT-003 | **COMPLETED:** `chat_history` added to LangGraph state and injected in `rewrite_query`                                                             | Follow-up questions are context-aware                     |
| **Request Logging / Analytics**                     | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)         | No logging middleware, no analytics DB table                                                                                                       | Can't track usage or debug production issues              |
| **WebSocket/Realtime Endpoint**                     | Implied by streaming                                                                   | Not built                                                                                                                                          | No push-based updates                                     |

### Frontend

| Gap                                  | Documented In                                                                          | Actual State                                                                                                                                          | Impact                                            |
| ------------------------------------ | -------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| **ComplianceTable Component**        | [plan.md](file:///home/mohan/Documents/Projects/legAi/docs/plan.md) Phase 6            | **Does not exist**                                                                                                                                    | No UI for compliance extraction results           |
| **AmendmentDiffViewer** — functional | [plan.md](file:///home/mohan/Documents/Projects/legAi/docs/plan.md) Phase 6            | [DiffViewer.tsx](file:///home/mohan/Documents/Projects/legAi/frontend/src/components/DiffViewer.tsx) exists but is only **746 bytes** — likely a stub | No real amendment diff rendering                  |
| **Mobile-Responsive Design**         | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)         | No `@media` breakpoints or responsive design in CSS                                                                                                   | Broken on phones/tablets                          |
| **Dark/Light Theme Toggle**          | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)         | CSS vars exist for dark mode, but **no toggle button** in UI                                                                                          | Stuck on one theme                                |
| **Streaming Message Display**        | [imple_jun_15.md](file:///home/mohan/Documents/Projects/legAi/docs/imple_jun_15.md)    | No SSE/streaming consumer in frontend; `fetch` awaits full response                                                                                   | No typewriter effect; long wait times feel broken |
| **Knowledge Graph Explorer**         | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md) FUT-005 | Not built                                                                                                                                             | No visual graph exploration                       |
| **Export Answers as PDF**            | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md) FUT-014 | Not built                                                                                                                                             | Can't save/share results                          |
| **Keyboard Shortcuts**               | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)         | Not built                                                                                                                                             | Power users can't navigate quickly                |
| **Bookmark/Save Queries**            | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)         | Chat history is in `localStorage` only                                                                                                                | History lost on clear/different browser           |

### AI / Pipeline

| Gap                                 | Documented In                                                                                | Actual State                                                                                                                           | Impact                                               |
| ----------------------------------- | -------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| **Data Re-Ingestion**               | [plan.md](file:///home/mohan/Documents/Projects/legAi/docs/plan.md) Phase 1 checklist        | Checked items say "implemented" but unchecked items include: `Re-ingest all 3 acts`, `Cross-store validation`, `Test chunk boundaries` | **Critical:** Qdrant/Neo4j may have stale or no data |
| **Context Optimization (CHG-010)**  | [finally_changes.md](file:///home/mohan/Documents/Projects/legAi/docs/finally%20_changes.md) | `config.yaml` has `enable_context_optimization: false`                                                                                 | Sending unnecessary text to LLM wastes tokens        |
| **User Feedback Loop (CHG-012)**    | [finally_changes.md](file:///home/mohan/Documents/Projects/legAi/docs/finally%20_changes.md) | `config.yaml` has `enable_user_feedback: false`, no feedback table in DB                                                               | No way to improve retrieval quality                  |
| **Provenance Tracking (CHG-014)**   | [finally_changes.md](file:///home/mohan/Documents/Projects/legAi/docs/finally%20_changes.md) | `config.yaml` has `enable_provenance_tracking: false`, no provenance model                                                             | Can't audit chunk origins                            |
| **Versioned Legislation (CHG-013)** | [finally_changes.md](file:///home/mohan/Documents/Projects/legAi/docs/finally%20_changes.md) | No version model, no temporal validity in Neo4j                                                                                        | Can't distinguish current vs. amended text           |
| **Retrieval Quality Benchmarks**    | [future.md (docs)](file:///home/mohan/Documents/Projects/legAi/docs/future.md)               | No MRR/NDCG evaluation set, no benchmark script                                                                                        | No way to measure if retrieval is actually good      |
| **Confidence Score Calibration**    | CHG-008                                                                                      | Score is computed but **never calibrated** against ground truth                                                                        | Confidence numbers may be meaningless                |

---

## 🟠 What Is INCOMPLETE (Partially Built)

### Backend

| Item                                                                                                       | Current State                        | What's Missing                                                        |
| ---------------------------------------------------------------------------------------------------------- | ------------------------------------ | --------------------------------------------------------------------- |
| [amendments.py](file:///home/mohan/Documents/Projects/legAi/backend/app/routers/amendments.py)             | Queries PostgreSQL `Amendment` table | Should query Neo4j `AMENDS` edges for temporal chain traversal        |
| [compliance.py](file:///home/mohan/Documents/Projects/legAi/backend/app/routers/compliance.py)             | Returns **mocked** data              | Needs real Neo4j traversal + LLM extraction via LangGraph             |
| [cache.py](file:///home/mohan/Documents/Projects/legAi/backend/app/cache.py)                               | In-memory dict cache                 | Should use Redis/Valkey for persistence and cross-process sharing     |
| [analyzer_workflow.py](file:///home/mohan/Documents/Projects/legAi/backend/app/graph/analyzer_workflow.py) | 33KB, 6-node graph                   | Tightly coupled; no streaming output node; large monolith             |
| Error handling in [qa.py](file:///home/mohan/Documents/Projects/legAi/backend/app/routers/qa.py)           | Basic try/catch                      | No structured error codes, no retry on transient failures             |
| `docker-compose.yml`                                                                                       | All 3 services defined               | No resource limits, no Redis service, no healthcheck-based depends_on |

### Frontend

| Item                                                                                                    | Current State               | What's Missing                                                     |
| ------------------------------------------------------------------------------------------------------- | --------------------------- | ------------------------------------------------------------------ |
| [page.tsx (main)](file:///home/mohan/Documents/Projects/legAi/frontend/src/app/page.tsx)                | Chat UI with BYOK settings  | No streaming display, no error boundaries, no loading skeleton     |
| [analyze/page.tsx](file:///home/mohan/Documents/Projects/legAi/frontend/src/app/analyze/page.tsx)       | File upload form exists     | No progress bar for upload, no result caching, no export           |
| [admin/page.tsx](file:///home/mohan/Documents/Projects/legAi/frontend/src/app/admin/page.tsx)           | Basic dashboard             | No real-time ingestion logs, no system metrics, no model status    |
| [amendments/page.tsx](file:///home/mohan/Documents/Projects/legAi/frontend/src/app/amendments/page.tsx) | Basic UI                    | No real diff rendering, DiffViewer is a 746B stub                  |
| [globals.css](file:///home/mohan/Documents/Projects/legAi/frontend/src/app/globals.css)                 | CSS variables + base styles | No responsive breakpoints, no print styles, limited animations     |
| [ChatLayout.tsx](file:///home/mohan/Documents/Projects/legAi/frontend/src/components/ChatLayout.tsx)    | Sidebar + main area         | Sidebar has static navigation; no new-chat button clears correctly |

### AI / Pipeline

| Item                  | Current State                                                                                                   | What's Missing                                                                     |
| --------------------- | --------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Intent classification | Keyword heuristic in [intent.py](file:///home/mohan/Documents/Projects/legAi/backend/app/graph/nodes/intent.py) | Should use LLM-based classification for ambiguous queries                          |
| Query rewriting       | Implemented                                                                                                     | Not validated with A/B testing or metrics                                          |
| Citation verification | Set-diff + text match                                                                                           | No fuzzy matching for paraphrased citations                                        |
| Ingestion pipeline    | All stages coded                                                                                                | **Not verified end-to-end** with Qdrant + Neo4j (cross-store validation unchecked) |

---

## 🟢 Improvement Recommendations

### Backend — High Impact

| #   | Improvement                                                                                                                                    | Effort  | Impact                                  |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------- | --------------------------------------- |
| B1  | **Implement real Compliance router** — wire it through LangGraph like QA, using Neo4j IMPOSES edges                                            | 2 days  | 🔴 Unblocks compliance feature entirely |
| B2  | **Implement real Amendments router** — add Neo4j `AMENDS` edge traversal for temporal chain                                                    | 1 day   | 🔴 Unblocks diff viewer feature         |
| B3  | **Add SSE streaming endpoint** (`/v1/qa/stream`) using FastAPI `StreamingResponse` + LangGraph streaming                                       | 2 days  | 🟢 **COMPLETED**                        |
| B4  | **Replace in-memory cache with Redis** — add Redis to docker-compose, update `cache.py`                                                        | 1 day   | 🟠 Cache survives restarts              |

| B6  | **Add request logging middleware** — log query, latency, provider, token count to PostgreSQL                                                   | 0.5 day | 🟡 Observability                        |
| B7  | **Add health check for all services** — `/health` should ping Qdrant, Neo4j, Ollama individually                                               | 0.5 day | 🟡 Operational reliability              |
| B8  | **Implement Case Bundles API** — models + Qdrant collection + endpoints per [future.md](file:///home/mohan/Documents/Projects/legAi/future.md) | 3 days  | 🟠 Major new feature                    |

### Frontend — High Impact

| #   | Improvement                                                                                  | Effort  | Impact                                            |
| --- | -------------------------------------------------------------------------------------------- | ------- | ------------------------------------------------- |
| F1  | **SSE streaming consumer** — show tokens as they arrive (typewriter effect)                  | 1 day   | 🔴 Eliminates "dead screen" during LLM generation |
| F2  | **Mobile responsive layout** — add `@media` breakpoints to all CSS modules                   | 1 day   | 🟠 Usable on phones                               |
| F3  | **Dark/light theme toggle** — add toggle button in sidebar, persist to localStorage          | 0.5 day | 🟡 User preference                                |
| F4  | **Real DiffViewer component** — side-by-side or inline diff for amendment text               | 1 day   | 🟠 Functional amendments page                     |
| F5  | **ComplianceTable component** — table showing obligations, penalties, deadlines, authorities | 1 day   | 🟠 Functional compliance page                     |
| F6  | **Loading skeletons** — shimmer/skeleton UI instead of blank or simple spinner               | 0.5 day | 🟡 Premium feel                                   |
| F7  | **Error boundaries** — catch React errors gracefully instead of white screen                 | 0.5 day | 🟡 Reliability                                    |
| F8  | **PDF export** — use `html2canvas` or `jsPDF` to export chat answers                         | 1 day   | 🟡 Professional output                            |
| F9  | **Micro-animations** — message slide-in, citation card expand, sidebar transitions           | 1 day   | 🟡 Polish                                         |
| F10 | **Interactive Graph Explorer** — D3.js or Cytoscape.js to visualize Neo4j relationships      | 3 days  | 🟢 Impressive demo feature                        |

### AI / Pipeline — High Impact

| #   | Improvement                                                                                          | Effort  | Impact                                              |
| --- | ---------------------------------------------------------------------------------------------------- | ------- | --------------------------------------------------- |
| A1  | **Verify data in Qdrant + Neo4j** — run `run_ingestion.py` end-to-end and confirm cross-store counts | 0.5 day | 🔴 **Critical** — nothing works if stores are empty |
| A2  | **Build evaluation dataset** — 50 curated Q&A pairs with expected citations for MRR/NDCG             | 2 days  | 🟠 Only way to know if retrieval is good            |
| A3  | **Multi-turn conversation memory** — add chat history to LangGraph state, sliding window             | 1 day   | 🟢 **COMPLETED**                                    |
| A4  | **LLM-based intent classification** — replace keyword heuristic with a small LLM call                | 1 day   | 🟡 Better intent accuracy                           |
| A5  | **Confidence score calibration** — correlate computed scores with human correctness judgments        | 2 days  | 🟡 Meaningful confidence numbers                    |
| A6  | **Context optimization** — implement CHG-010 to trim irrelevant surrounding text                     | 1 day   | 🟡 Fewer tokens, faster inference                   |
| A7  | **Versioned legislation support** — add version fields to Neo4j nodes, temporal Cypher queries       | 3 days  | 🟠 Historical legal queries                         |
| A8  | **Fine-tune BGE-M3** on Indian legal corpus                                                          | 1 week  | 🟢 Better retrieval quality (long-term)             |

---

## Priority Matrix — What To Do First

```mermaid
graph LR
    subgraph P0["🔴 P0 — Do Before Any Demo"]
        A1["A1: Verify Qdrant/Neo4j data"]
        B1["B1: Real compliance router"]
        B2["B2: Real amendments router"]
    end

    subgraph P1["🟠 P1 — High-Value Improvements"]
        B3["B3: SSE streaming"]
        F1["F1: Streaming frontend"]
        F2["F2: Mobile responsive"]
        A3["A3: Multi-turn memory"]
        F4["F4: DiffViewer"]
        F5["F5: ComplianceTable"]
        B4["B4: Redis cache"]
    end

    subgraph P2["🟡 P2 — Polish & Maturity"]

        F3["F3: Theme toggle"]
        F6["F6: Loading skeletons"]
        A2["A2: Eval dataset"]
        A5["A5: Confidence calibration"]
    end

    P0 --> P1 --> P2
```

---

## Documentation Gaps

| Issue                                 | Details                                                                                                            |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| **Stale `.agents/last_updated.md`**   | Last entry is July 6, 2026 — but `completed.md` shows work through July 24. Context log is out of sync.            |
| **Stale `docs/last_updated.md`**      | Last entry is June 20, 2026 — massively behind actual work done                                                    |
| **Duplicate files**                   | `future.md` exists in both root and `docs/` with different content (root = Case Bundles spec, docs = full roadmap) |
| **`docs/jun 20.md`**                  | Describes FAISS/NetworkX era workflow (now deprecated). Should be archived or deleted.                             |
| **`docs/old_implementation_plan.md`** | References Phase 2-3 of the Student Edition. Completely obsolete.                                                  |
| **No API documentation**              | No OpenAPI export, no Postman collection, no endpoint reference doc                                                |
| **No architecture diagram**           | `lip_architecture.mermaid` exists but workflow.md has inline mermaid that is more current                          |

---

## Testing Gaps

| Area               | Current                                | Needed                                                             |
| ------------------ | -------------------------------------- | ------------------------------------------------------------------ |
| Backend unit tests | 14 files, ~1626 lines, 120 passing     | All mocked — no integration tests with real services               |
| Frontend tests     | **Zero**                               | At least component-level tests with React Testing Library          |
| Ingestion tests    | `ingestion/tests/test_parsers.py` only | Need tests for chunker, Neo4j builder, Qdrant builder              |
| E2E tests          | None                                   | Need at least one: query → API → LLM → response with real services |
| Load tests         | None                                   | Locust/k6 for concurrent query handling                            |
| Retrieval quality  | No evaluation                          | Need MRR, NDCG, Recall@k benchmarks                                |

---

> [!IMPORTANT]
> The single most critical action is **A1: Verify that Qdrant and Neo4j actually have data**. The plan.md checklist shows ingestion code was written but `Re-ingest all 3 acts` and `Cross-store validation` remain **unchecked**. If the vector store and graph are empty, the entire pipeline returns nothing.
