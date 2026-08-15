# AI Slop Audit — legAi

Comprehensive audit of AI-generated bloat across the entire project root. Each finding is categorized, located by file and line, and includes a concrete remediation.

---

## Legend

| Category | Meaning |
|---|---|
| **MARKETING** | "Enterprise", "Enterprise-grade", or similar puffery that adds zero information |
| **ASPIRATIONAL** | Docstring describes the code as more capable than it is, or restates the obvious |
| **VERBOSE** | Module-level docstring that repeats what the function signatures already say |
| **DUPLICATE** | Identical code/logic copy-pasted across files |
| **BANNER** | `# ══════════` separator banners — pure decoration, no semantic value |
| **REDUNDANT** | Comment that says the same thing as the line directly below it |
| **DEAD** | Comment referencing a deleted or non-existent feature/architecture |

---

## 1. DUPLICATE — `_extract_json` copy-pasted between files

The exact same JSON-extraction function exists in two places:

| File | Function Name | Lines |
|---|---|---|
| `backend/app/llm/llm_client.py` | `extract_json` | 85–117 |
| `backend/app/agents/reasoning.py` | `_extract_json` | 146–175 |

**Fix:** Delete `_extract_json` from `reasoning.py`. It is never called — `reasoning.py` already uses `get_llm_client()` which calls the canonical `extract_json` internally.

---

## 2. MARKETING — "Enterprise" puffery

These strings add no technical information. Replace with plain descriptions.

| File | Line | Current | Replacement |
|---|---|---|---|
| `README.md` | 5 | `**Enterprise-grade RAG system for Indian legislative analysis**` | `**RAG system for Indian legislative analysis**` |
| `backend/app/main.py` | 99 | `"Enterprise RAG intelligence layer over Indian legislation. "` | `"RAG intelligence layer over Indian legislation. "` |
| `backend/app/main.py` | 232 | `"architecture": "Enterprise RAG (Qdrant + Neo4j + LangGraph)",` | `"architecture": "Hybrid RAG (Qdrant + Neo4j + LangGraph)",` |
| `ingestion/run_ingestion.py` | 2 | `...Platform (Enterprise Edition).` | `...Platform.` |
| `ingestion/run_ingestion.py` | 4 | `...targeting the Enterprise RAG stack:` | `...` (delete phrase) |
| `ingestion/run_ingestion.py` | 77 | `Run the full Enterprise ingestion pipeline.` | `Run the full ingestion pipeline.` |
| `ingestion/run_ingestion.py` | 408 | `description="LegAI Enterprise Ingestion — ..."` | `description="LegAI Ingestion — ..."` |
| `backend/app/retrieval/__init__.py` | 1 | `# Enterprise retrieval agents: ...` | `# Retrieval agents: ...` |

---

## 3. BANNER — Decorative separator comments (~66 lines)

| File | Count of banner pairs |
|---|---|
| `backend/app/graph/analyzer_workflow.py` | 9 pairs (18 lines) |
| `backend/app/llm/llm_client.py` | 4 pairs (8 lines) |
| `backend/app/agents/reasoning.py` | 1 pair (2 lines) |
| `backend/app/routers/analyze.py` | 2 pairs (4 lines) |

**Fix:** Replace `# ══════...` / `# Title` / `# ══════...` with `# --- Title ---`

---

## 4. VERBOSE — Module docstrings that restate the obvious

Trim each to one sentence:

| File | Lines | Fix |
|---|---|---|
| `routers/search.py` | 1–9 | `"""Search Router — POST /v1/search."""` |
| `routers/qa.py` | 1–8 | `"""Q&A Router — POST /v1/qa."""` |
| `routers/analyze.py` | 1–11 | `"""Analyze Router — POST /v1/analyze and /v1/analyze/upload."""` |
| `routers/streaming.py` | 1–5 | `"""SSE Streaming Router — POST /v1/qa/stream."""` |
| `routers/amendments.py` | 1–5 | `"""Amendments Router — GET /v1/amendments/{section_id}."""` |
| `routers/compliance.py` | 1–5 | `"""Compliance Router — POST /v1/compliance/extract."""` |
| `routers/admin.py` | 1–5 | `"""Admin Router — stats, cache, and ingestion controls."""` |
| `llm/llm_client.py` | 1–23 | 4-line max (see report) |
| `agents/reasoning.py` | 1–15 | 1-line (see §7 — DEAD) |
| `agents/citation_verification.py` | 1–15 | 3-line max |
| All 8 ingestion files | 1–25 each | ≤3 lines each |

---

## 5. ASPIRATIONAL — Function docstrings overclaiming behavior

| File | Function | Lines | Fix |
|---|---|---|---|
| `routers/search.py` | `search()` | 94–111 | `"""Hybrid search with RRF fusion and cross-encoder reranking."""` |
| `routers/qa.py` | `qa_endpoint()` | 32–48 | `"""Answer a legal question via the LangGraph RAG pipeline."""` |
| `llm/llm_client.py` | `UnifiedLLMClient` class | 125–135 | `"""Multi-provider chat completion client (BYOK)."""` |
| `llm/llm_client.py` | `chat_completion()` | 160–180 | 1-line summary |
| All 7 graph nodes | "Updates state with:" blocks | various | Trim to 1-line docstrings |
| `analyzer_workflow.py` | 6 node functions | various | Same |

---

## 6. DEAD — Stale module docstring in `reasoning.py`

`backend/app/agents/reasoning.py` L1–15:

- Says "Ollama LLM Client" but class is `Reasoner` using unified BYOK client
- Says "synchronous" but `generate()` is `async`
- Says "6GB VRAM reserved for 30B model" — dead, BYOK uses cloud APIs

**Fix:** `"""LLM reasoning agent — prompt construction, JSON parsing, intent classification."""`

---

## 7. REDUNDANT — Inline comments restating the code

| File | Line | Comment |
|---|---|---|
| `routers/search.py` | 153, 207, 228, 241, 250 | Phase 1/2/3/4 labels on self-evident code |
| `routers/qa.py` | 77, 86 | "Invoke the LangGraph pipeline" / "Convert raw citation dicts" |
| `graph/nodes/retrieval.py` | 101, 122, 133 | CHG-004/CHG-006 tags on self-documenting code |
| `graph/nodes/verify.py` | 1–14 | Module docstring repeating `citation_verification.py` |
| `routers/compliance.py` | 47–49 | Speculative comment about intent classification |

**Fix:** Delete all.

---

## 8. VERBOSE — TypedDict inline comments

- `backend/app/graph/analyzer_workflow.py` L46–83: Every field has trailing comment + section separators
- `backend/app/graph/state.py`: Same pattern

**Fix:** Remove trailing comments that restate field names.

---

## 9. DUPLICATE — Confidence score logic duplicated

| File | Location |
|---|---|
| `graph/nodes/format.py` L18–76 | `_compute_confidence()` |
| `graph/analyzer_workflow.py` L624–665 | Inline in `format_report_node()` |

Same 4-signal algorithm. **Fix:** Extract shared utility function.

---

## 10. DUPLICATE — Retrieval helpers duplicated

| File 1 | File 2 |
|---|---|
| `routers/search.py` L33–86 | `graph/nodes/retrieval.py` L25–86 |

Identical `_run_qdrant`, `_run_postgres`, `_run_neo4j` wrappers.

**Fix:** Move to shared `retrieval/helpers.py`.

---

## 11. DUPLICATE — Citation-building loop duplicated (3×)

1. `graph/analyzer_workflow.py` L668–680
2. `graph/analyzer_workflow.py` L810–822
3. `routers/qa.py` L87–99

**Fix:** Extract `build_citations_from_chunks()` helper.

---

## Summary

| Category | Count | Lines |
|---|---|---|
| DUPLICATE code | 4 instances | ~120 |
| MARKETING puffery | 8 strings | 8 |
| BANNER decorators | 15 pairs | 30 |
| VERBOSE module docstrings | 13 files | ~180 |
| ASPIRATIONAL function docstrings | 12 functions | ~150 |
| DEAD references | 1 module docstring | 15 |
| REDUNDANT inline comments | 12 comments | 15 |
| VERBOSE type comments | 2 TypedDicts + config | ~50 |
| **Total removable** | | **~568 lines** |

---

## Execution Priority

1. **DUPLICATE code (§1, §9, §10, §11)** — Highest risk, creates divergence bugs. Fix first.
2. **DEAD docstring (§6)** — Actively misleading. Fix immediately.
3. **MARKETING (§2)** — Quick grep-and-replace.
4. **VERBOSE module docstrings (§4)** — Trim in one pass.
5. **ASPIRATIONAL function docstrings (§5)** — Trim in one pass.
6. **BANNER / REDUNDANT / VERBOSE type comments (§3, §7, §8)** — Cosmetic; do last.
