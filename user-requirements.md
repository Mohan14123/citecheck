# Legislative Intelligence Platform — User Requirements Registry

> **Purpose:** Single source of truth for what the user wants built. Append-only — never delete old entries, only update their **Status** column.  
> **How to update:** Add new requirements to the bottom of the relevant table. If a requirement changes scope, add a new row referencing the old `REQ-ID` and mark the old one `SUPERSEDED`.

---

## User Decisions & Exclusions

> These are explicit user decisions that override the gap analysis. They prevent scope creep.

| Decision ID | Date | Decision | Reason |
|---|---|---|---|
| DEC-001 | 2026-08-03 | **No auth / rate limiting** — skip JWT, API keys, rate limiter | Not deploying to production yet. Will revisit if deployment plan changes. |
| DEC-002 | 2026-08-03 | **Wait on all frontend/UI changes** — user will provide design mockups | Previous AI-generated UI did not match user expectations. User will send their own designs. |
| DEC-003 | 2026-08-03 | **Wait on Case Bundles** — user will clarify requirements separately | Requirements were misunderstood previously. User will re-specify. |

---

## Functional Requirements

### Backend

| REQ-ID | Date Added | Requirement | Priority | Status | Notes |
|---|---|---|---|---|---|
| REQ-B001 | 2026-08-03 | Compliance router must use real Neo4j traversal + LLM extraction, not mock data | 🔴 P0 | `PENDING` | Currently returns hardcoded mock in `compliance.py` |
| REQ-B002 | 2026-08-03 | Amendments router must query Neo4j `AMENDS` edges for temporal amendment chains | 🔴 P0 | `PENDING` | Currently queries only PostgreSQL |
| REQ-B003 | 2026-08-03 | SSE streaming endpoint (`/v1/qa/stream`) for real-time token delivery | 🟠 P1 | `DONE` | Implemented in `streaming.py` |
| REQ-B004 | 2026-08-03 | Replace in-memory dict cache with Redis/Valkey (persistent, cross-process) | 🟠 P1 | `PENDING` | Current `cache.py` loses state on restart |
| REQ-B005 | 2026-08-03 | Request logging middleware (query, latency, provider, token count → PostgreSQL) | 🟡 P2 | `PENDING` | |
| REQ-B006 | 2026-08-03 | Health endpoint must individually ping Qdrant, Neo4j, PostgreSQL, Ollama | 🟡 P2 | `PENDING` | Current `/health` does basic checks |
| REQ-B007 | 2026-08-03 | Case Bundles API — persistent per-project document storage + scoped retrieval | 🟠 P1 | `ON HOLD` | Waiting for user to clarify requirements (DEC-003) |

### Frontend

| REQ-ID | Date Added | Requirement | Priority | Status | Notes |
|---|---|---|---|---|---|
| REQ-F001 | 2026-08-03 | Complete UI redesign based on user-provided mockups | 🔴 P0 | `ON HOLD` | Waiting for user to send designs (DEC-002) |
| REQ-F002 | 2026-08-03 | SSE streaming message display (typewriter effect) | 🟠 P1 | `BLOCKED` | Blocked by REQ-B003 (backend streaming) |
| REQ-F003 | 2026-08-03 | Real DiffViewer component for amendment text comparison | 🟠 P1 | `ON HOLD` | Waiting for UI design direction |
| REQ-F004 | 2026-08-03 | ComplianceTable component for obligation/penalty display | 🟠 P1 | `ON HOLD` | Waiting for UI design direction |
| REQ-F005 | 2026-08-03 | Mobile-responsive layout | 🟠 P1 | `ON HOLD` | Waiting for UI design direction |
| REQ-F006 | 2026-08-03 | Dark/light theme toggle | 🟡 P2 | `ON HOLD` | Waiting for UI design direction |

### AI / Pipeline

| REQ-ID | Date Added | Requirement | Priority | Status | Notes |
|---|---|---|---|---|---|
| REQ-A001 | 2026-08-03 | Verify Qdrant + Neo4j have data — run full ingestion + cross-store validation | 🔴 P0 | `PENDING` | Plan.md shows ingestion items unchecked |
| REQ-A002 | 2026-08-03 | Multi-turn conversation memory (chat history in LangGraph state, sliding window) | 🟠 P1 | `DONE` | Included via `chat_history` passing to graph state |
| REQ-A003 | 2026-08-03 | Build retrieval evaluation dataset (50 Q&A pairs, expected citations) | 🟠 P1 | `PENDING` | No way to measure retrieval quality |
| REQ-A004 | 2026-08-03 | LLM-based intent classification (replace keyword heuristic) | 🟡 P2 | `PENDING` | |
| REQ-A005 | 2026-08-03 | Context optimization — trim irrelevant text before LLM (CHG-010) | 🟡 P2 | `PENDING` | `config.yaml` has it disabled |
| REQ-A006 | 2026-08-03 | Confidence score calibration against ground truth | 🟡 P2 | `PENDING` | Scores exist but may be meaningless |
| REQ-A007 | 2026-08-03 | Versioned legislation — temporal validity in Neo4j nodes | 🟠 P1 | `PENDING` | Can't distinguish current vs. amended text |

---

## Status Legend

| Status | Meaning |
|---|---|
| `PENDING` | Approved and ready to be worked on |
| `ON HOLD` | Waiting for external input (user designs, clarification) |
| `BLOCKED` | Depends on another requirement |
| `IN PROGRESS` | Currently being implemented |
| `DONE` | Completed and verified |
| `SUPERSEDED` | Replaced by a newer requirement (reference the new REQ-ID in Notes) |
| `CANCELLED` | Explicitly dropped by user decision |

---

## Change Log

> Append new entries below. Never delete old entries.

| Date | Change | By |
|---|---|---|
| 2026-08-03 | Initial requirements extracted from gap analysis of all `/docs` files | Agent |
| 2026-08-03 | Removed auth/rate limiting per user decision (DEC-001) | User |
| 2026-08-03 | All frontend items set to `ON HOLD` pending user mockup designs (DEC-002) | User |
| 2026-08-03 | Case Bundles set to `ON HOLD` pending user requirement clarification (DEC-003) | User |
| 2026-08-08 | Completed REQ-B003 (SSE streaming) and REQ-A002 (Multi-turn memory) | Agent |
