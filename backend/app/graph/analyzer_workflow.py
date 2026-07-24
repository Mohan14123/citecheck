"""
Document Analyzer LangGraph Pipeline for the Legislative Intelligence Platform.

A 6-node LangGraph StateGraph that analyzes uploaded legal documents
(court bills, contracts, regulatory filings) against the ingested
Indian legislation corpus to identify legal violations.

Pipeline Flow:
    extract → hybrid_retrieve → rerank → reason_violations → verify_citations → format_report → END

Nodes:
    1. extract           — LLM summarizes the document, identifies cause, parties, key facts
    2. hybrid_retrieve   — Full hybrid retrieval (Qdrant + PostgreSQL + Neo4j) with RRF fusion
    3. rerank            — BGE-Reranker-v2-m3 cross-encoder reranking → top-6
    4. reason_violations — LLM deep analysis: acts violated, penalties, authorities, severity
    5. verify_citations  — Deterministic set-diff check (cited IDs vs context IDs)
    6. format_report     — Confidence scoring + final structured JSON assembly

Usage:
    from backend.app.graph.analyzer_workflow import ainvoke_analyzer_pipeline
    result = await ainvoke_analyzer_pipeline(
        document_text="...",
        provider="groq",
        api_key="gsk_xxx...",
    )
"""

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from backend.app.config import get_pipeline_config
from backend.app.llm.llm_client import get_llm_client, extract_json

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════
# Analyzer Pipeline State
# ══════════════════════════════════════════════════════════════


class AnalyzerState(TypedDict, total=False):
    """State object for the analyzer LangGraph pipeline."""

    # ── Input ────────────────────────────────────────────────
    document_text: str              # Raw uploaded document text
    llm_provider: str               # BYOK: provider name (groq/grok/openai/ollama)
    llm_api_key: str                # BYOK: user's API key

    # ── Extract Node Output ──────────────────────────────────
    summary: str                    # Plain-English document summary
    cause: str                      # Primary legal issue
    parties: List[str]              # Parties involved
    key_facts: List[str]            # Factual claims that may constitute violations
    search_queries: List[str]       # Optimized search queries for retrieval

    # ── Retrieval Output ─────────────────────────────────────
    qdrant_results: List[Dict]      # Qdrant semantic search hits
    postgres_results: List[Dict]    # PostgreSQL keyword hits
    neo4j_results: List[Dict]       # Neo4j structural traversal hits
    rrf_results: List[Dict]         # Merged RRF results (top-20)

    # ── Rerank Output ────────────────────────────────────────
    reranked_results: List[Dict]    # Cross-encoder filtered (top-6)
    context_chunks: List[Dict]      # Final context chunks for LLM

    # ── Reasoning Output ─────────────────────────────────────
    violations: List[Dict]          # Identified violations
    recommended_actions: List[str]  # Suggested legal actions
    overall_assessment: str         # Summary assessment

    # ── Verification Output ──────────────────────────────────
    verified: bool                  # Citation verification passed
    invalid_citations: List[str]    # Chunk IDs that failed verification

    # ── Output ───────────────────────────────────────────────
    confidence_score: float         # Multi-signal confidence (0.0-1.0)
    processing_metadata: Dict[str, Any]
    error: Optional[str]


# ══════════════════════════════════════════════════════════════
# Prompt Templates
# ══════════════════════════════════════════════════════════════

EXTRACT_SYSTEM_PROMPT = """You are a legal document analyst specializing in Indian law. Your task is to read a legal document (court order, bill, contract, regulatory filing) and extract structured information.

You must output STRICT JSON with the following fields:
{
  "summary": "A clear, plain-English summary of what the document is about (2-4 sentences)",
  "cause": "The primary legal cause, dispute, or issue in the document",
  "parties": ["List of parties involved (petitioner, respondent, company names, authorities)"],
  "key_facts": ["List of specific factual claims that could constitute legal violations"],
  "search_queries": ["3-5 optimized search queries to find relevant Indian legal sections. Use precise legal terminology like 'loan to director prohibition', 'data protection penalty', 'consumer complaint jurisdiction'"]
}"""

VIOLATIONS_SYSTEM_PROMPT = """You are a legal auditor specializing in Indian legislation. Compare the provided document against the retrieved legal sections to identify specific violations.

CRITICAL RULES:
1. Only identify violations that are DIRECTLY supported by the retrieved legal sections.
2. For each violation, cite the EXACT chunk_id from the context.
3. Extract the penalty, responsible authority, and severity from the section text.
4. If a section does not mention a penalty, write "Not specified in this section".
5. Severity classification:
   - "criminal" = involves imprisonment or criminal prosecution
   - "major" = involves significant fines (>₹1 lakh) or regulatory action
   - "minor" = involves small fines, warnings, or procedural violations

OUTPUT FORMAT (strict JSON):
{
  "violations": [
    {
      "act_id": "act identifier from the section (e.g. companies_act_2013)",
      "section": "section number (e.g. 185)",
      "section_title": "title of the section if available",
      "chunk_id": "exact chunk_id from the context sections",
      "reason": "Detailed explanation of HOW the document facts violate this specific section",
      "penalty": "Exact penalty text from the section (imprisonment, fine amounts, etc.)",
      "authority": "Responsible authority or tribunal from the section (e.g. ROC, NCLT, CERT-In)",
      "severity": "criminal | major | minor",
      "section_text_excerpt": "Short verbatim excerpt from the section that establishes the violation"
    }
  ],
  "recommended_actions": ["List of recommended legal actions based on violations found"],
  "overall_assessment": "Brief overall assessment summarizing the number and nature of violations"
}"""


# ══════════════════════════════════════════════════════════════
# Node 1: Extract
# ══════════════════════════════════════════════════════════════


async def extract_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Extract structured information from the uploaded document.

    Uses the LLM to summarize the document, identify the legal cause,
    parties involved, key facts, and generate optimized search queries.
    """
    start = time.time()
    document_text = state.get("document_text", "")
    provider = state.get("llm_provider", "groq")
    api_key = state.get("llm_api_key", "")

    # Truncate very long documents to fit context window
    if len(document_text) > 15000:
        document_text = document_text[:15000] + "\n\n[... document truncated for analysis ...]"

    prompt = f"""DOCUMENT TO ANALYZE:
---
{document_text}
---

Analyze this document and respond with the required JSON format."""

    try:
        client = get_llm_client()
        result = await client.quick_completion(
            prompt=prompt,
            system_prompt=EXTRACT_SYSTEM_PROMPT,
            provider=provider,
            api_key=api_key,
            json_mode=True,
            temperature=0.2,
            max_tokens=2048,
        )

        data = result.get("parsed") or {}
        if not data and result.get("content"):
            data = extract_json(result["content"]) or {}

    except Exception as e:
        logger.error(f"Extract node failed: {e}")
        # Fallback: generate basic search queries from document text
        data = {
            "summary": "Failed to parse document with LLM.",
            "cause": "Unknown",
            "parties": [],
            "key_facts": [],
            "search_queries": [document_text[:200]],
        }

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["extract_time_ms"] = elapsed
    meta["extract_model"] = result.get("model", "") if "result" in dir() else ""

    return {
        "summary": data.get("summary", ""),
        "cause": data.get("cause", ""),
        "parties": data.get("parties", []),
        "key_facts": data.get("key_facts", []),
        "search_queries": data.get("search_queries", [document_text[:200]]),
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Node 2: Hybrid Retrieve
# ══════════════════════════════════════════════════════════════


async def hybrid_retrieve_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Full hybrid retrieval across all three sources.

    Runs Qdrant (semantic), PostgreSQL (keyword), and Neo4j (structural)
    retrieval for each search query, then merges via RRF fusion.
    Reuses the exact same retrieval modules as the QA pipeline.
    """
    start = time.time()
    search_queries = state.get("search_queries", [])

    if not search_queries:
        logger.warning("No search queries for retrieval")
        return {
            "qdrant_results": [],
            "postgres_results": [],
            "neo4j_results": [],
            "rrf_results": [],
            "processing_metadata": {
                **state.get("processing_metadata", {}),
                "retrieval_time_ms": 0,
            },
        }

    pipeline_cfg = get_pipeline_config()
    retrieval_cfg = pipeline_cfg.get("retrieval", {})

    all_qdrant = []
    all_postgres = []
    all_neo4j = []

    # Run retrieval for each search query
    for query in search_queries[:5]:  # Cap at 5 queries
        if not query.strip():
            continue

        # ── Qdrant semantic search ──────────────────────────
        if retrieval_cfg.get("enable_qdrant", True):
            try:
                from backend.app.retrieval.qdrant_search import get_qdrant_agent

                agent = get_qdrant_agent()
                results = agent.search(query=query, top_k=10)
                all_qdrant.extend(results)
                logger.info(f"  Qdrant ({query[:40]}...): {len(results)} hits")
            except Exception as e:
                logger.error(f"  Qdrant search failed for '{query[:40]}': {e}")

        # ── PostgreSQL keyword search ───────────────────────
        if retrieval_cfg.get("enable_postgres_fts", True):
            try:
                from backend.app.retrieval.postgres_search import get_postgres_agent
                from backend.app.database import SessionLocal

                agent = get_postgres_agent()
                db = SessionLocal()
                try:
                    results = agent.search(query=query, db=db, top_k=10)
                    all_postgres.extend(results)
                    logger.info(f"  PostgreSQL ({query[:40]}...): {len(results)} hits")
                finally:
                    db.close()
            except Exception as e:
                logger.error(f"  PostgreSQL search failed for '{query[:40]}': {e}")

    # ── Neo4j structural search (using seed IDs from Qdrant + PG) ──
    if retrieval_cfg.get("enable_neo4j", True):
        seed_ids = set()
        for r in all_qdrant[:10]:
            sid = r.get("section_id")
            if sid:
                seed_ids.add(sid)
        for r in all_postgres[:10]:
            sid = r.get("section_id")
            if sid:
                seed_ids.add(sid)

        if seed_ids:
            try:
                from backend.app.retrieval.neo4j_search import get_neo4j_agent

                agent = get_neo4j_agent()
                neo4j_results = await asyncio.to_thread(
                    agent.search, list(seed_ids), 2, 20
                )
                all_neo4j.extend(neo4j_results)
                logger.info(f"  Neo4j: {len(neo4j_results)} from {len(seed_ids)} seeds")
            except Exception as e:
                logger.error(f"  Neo4j search failed: {e}")

    # ── RRF Fusion ──────────────────────────────────────────
    # Deduplicate before merging
    seen_chunks = set()
    deduped_qdrant = []
    for r in all_qdrant:
        key = r.get("chunk_id", r.get("section_id", ""))
        if key not in seen_chunks:
            seen_chunks.add(key)
            deduped_qdrant.append(r)

    seen_chunks_pg = set()
    deduped_postgres = []
    for r in all_postgres:
        key = r.get("section_id", r.get("chunk_id", ""))
        if key not in seen_chunks_pg:
            seen_chunks_pg.add(key)
            deduped_postgres.append(r)

    try:
        from backend.app.retrieval.rrf_merge import merge_results

        rrf_results = merge_results(
            [deduped_qdrant, deduped_postgres, all_neo4j],
            top_k=20,
        )
    except Exception as e:
        logger.error(f"RRF merge failed: {e}")
        rrf_results = deduped_qdrant[:20]  # Fallback to Qdrant results

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["retrieval_time_ms"] = elapsed
    meta["retrieval_counts"] = {
        "qdrant": len(deduped_qdrant),
        "postgres": len(deduped_postgres),
        "neo4j": len(all_neo4j),
        "rrf_merged": len(rrf_results),
    }

    logger.info(
        f"Analyzer retrieval: qdrant={len(deduped_qdrant)}, "
        f"pg={len(deduped_postgres)}, neo4j={len(all_neo4j)}, "
        f"rrf={len(rrf_results)} ({elapsed}ms)"
    )

    return {
        "qdrant_results": deduped_qdrant,
        "postgres_results": deduped_postgres,
        "neo4j_results": all_neo4j,
        "rrf_results": rrf_results,
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Node 3: Rerank
# ══════════════════════════════════════════════════════════════


async def rerank_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Cross-encoder reranking of RRF results.

    Uses BGE-Reranker-v2-m3 to rerank the top-20 RRF results
    against the document's key facts, producing the top-6 most
    relevant sections for the LLM context window.
    """
    start = time.time()
    rrf_results = state.get("rrf_results", [])
    key_facts = state.get("key_facts", [])
    cause = state.get("cause", "")

    if not rrf_results:
        return {
            "reranked_results": [],
            "context_chunks": [],
            "processing_metadata": {
                **state.get("processing_metadata", {}),
                "rerank_time_ms": 0,
            },
        }

    # Build reranking query from key facts + cause
    rerank_query = cause
    if key_facts:
        rerank_query += " " + " ".join(key_facts[:3])

    try:
        from backend.app.retrieval.reranker import get_reranker_agent

        reranker = get_reranker_agent()
        reranked = await asyncio.to_thread(
            reranker.rerank, rerank_query, rrf_results, 6
        )
    except Exception as e:
        logger.error(f"Reranker failed: {e}. Falling back to RRF top-6.")
        reranked = rrf_results[:6]

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["rerank_time_ms"] = elapsed
    meta["reranked_count"] = len(reranked)

    logger.info(f"Analyzer rerank: {len(rrf_results)} → {len(reranked)} ({elapsed}ms)")

    return {
        "reranked_results": reranked,
        "context_chunks": reranked,  # These become the LLM context
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Node 4: Reason Violations
# ══════════════════════════════════════════════════════════════


async def reason_violations_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Deep LLM analysis comparing document facts against
    retrieved legal sections to identify specific violations.

    Extracts: act/section, reason, penalty, authority, severity, and
    recommended legal actions.
    """
    start = time.time()
    document_text = state.get("document_text", "")
    context_chunks = state.get("context_chunks", [])
    provider = state.get("llm_provider", "groq")
    api_key = state.get("llm_api_key", "")
    cause = state.get("cause", "")
    key_facts = state.get("key_facts", [])

    if not context_chunks:
        logger.warning("No context chunks for violation analysis")
        return {
            "violations": [],
            "recommended_actions": [],
            "overall_assessment": "No relevant legal sections were found.",
            "processing_metadata": {
                **state.get("processing_metadata", {}),
                "reasoning_time_ms": 0,
                "no_context": True,
            },
        }

    # Build context block with chunk IDs for citation
    context_blocks = []
    for i, chunk in enumerate(context_chunks, 1):
        chunk_id = chunk.get("chunk_id", f"chunk_{i}")
        section_id = chunk.get("section_id", "")
        act_id = chunk.get("act_id", "")
        section_number = chunk.get("section_number", "")
        section_title = chunk.get("section_title", "")
        text = chunk.get("text", "")

        header = f"[SECTION {i}]"
        header += f"\nchunk_id: {chunk_id}"
        if section_id:
            header += f"\nsection_id: {section_id}"
        if act_id:
            header += f"\nact: {act_id}"
        if section_number:
            header += f"\nsection_number: {section_number}"
        if section_title:
            header += f"\ntitle: {section_title}"

        context_blocks.append(f"{header}\n---\n{text}\n")

    context_text = "\n".join(context_blocks)

    # Truncate document for the prompt
    doc_preview = document_text[:8000] if len(document_text) > 8000 else document_text

    # Build key facts summary
    facts_summary = ""
    if key_facts:
        facts_summary = "\n\nKEY FACTS FROM THE DOCUMENT:\n" + "\n".join(
            f"- {fact}" for fact in key_facts
        )

    prompt = f"""=== RETRIEVED LEGAL SECTIONS ===
{context_text}
=== END SECTIONS ===

=== DOCUMENT UNDER ANALYSIS ===
Primary Issue: {cause}
{facts_summary}

Full Document:
{doc_preview}
=== END DOCUMENT ===

Based ONLY on the retrieved legal sections above, identify all violations present in the document.
For each violation, you MUST use the exact chunk_id from the context sections.
Respond with the required JSON format."""

    try:
        client = get_llm_client()
        result = await client.quick_completion(
            prompt=prompt,
            system_prompt=VIOLATIONS_SYSTEM_PROMPT,
            provider=provider,
            api_key=api_key,
            json_mode=True,
            temperature=0.2,
            max_tokens=4096,
        )

        data = result.get("parsed") or {}
        if not data and result.get("content"):
            data = extract_json(result["content"]) or {}

        violations = data.get("violations", [])
        recommended_actions = data.get("recommended_actions", [])
        overall_assessment = data.get("overall_assessment", "")

    except Exception as e:
        logger.error(f"Reason violations node failed: {e}")
        violations = []
        recommended_actions = []
        overall_assessment = f"Analysis failed: {str(e)}"

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["reasoning_time_ms"] = elapsed
    meta["reasoning_model"] = result.get("model", "") if "result" in dir() else ""
    meta["violations_count"] = len(violations)

    logger.info(
        f"Analyzer reasoning: {len(violations)} violations, "
        f"{len(recommended_actions)} recommendations ({elapsed}ms)"
    )

    return {
        "violations": violations,
        "recommended_actions": recommended_actions,
        "overall_assessment": overall_assessment,
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Node 5: Verify Citations
# ══════════════════════════════════════════════════════════════


def verify_citations_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Deterministic citation verification.

    Checks that every chunk_id cited in the violations actually exists
    in the context_chunks. Uses pure Python set-difference logic.
    """
    start = time.time()
    violations = state.get("violations", [])
    context_chunks = state.get("context_chunks", [])

    # Build set of valid context chunk IDs
    context_ids = set()
    for chunk in context_chunks:
        chunk_id = chunk.get("chunk_id", "")
        if chunk_id:
            context_ids.add(chunk_id)

    # Extract cited chunk IDs from violations
    cited_ids = set()
    for v in violations:
        chunk_id = v.get("chunk_id", "")
        if chunk_id:
            cited_ids.add(chunk_id)

    # Set-difference check: invalid = cited - context
    invalid_ids = list(cited_ids - context_ids)

    verified = len(invalid_ids) == 0
    if cited_ids and not verified:
        logger.warning(
            f"Analyzer citation verification FAILED: "
            f"{len(invalid_ids)} invalid IDs: {invalid_ids}"
        )
    elif cited_ids:
        logger.info(
            f"Analyzer citation verification PASSED: "
            f"{len(cited_ids)} citations verified"
        )
    else:
        logger.info("No citations to verify (no chunk_ids in violations)")
        verified = True  # No citations = technically valid

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["verify_time_ms"] = elapsed

    return {
        "verified": verified,
        "invalid_citations": invalid_ids,
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Node 6: Format Report
# ══════════════════════════════════════════════════════════════


def format_report_node(state: AnalyzerState) -> dict:
    """
    LangGraph node: Assemble the final structured report with confidence scores.

    Computes a multi-signal confidence score based on:
    1. Verification status (40%)
    2. Number of violations with valid citations (20%)
    3. Reranker scores (25%)
    4. Source diversity (15%)
    """
    start = time.time()
    meta = state.get("processing_metadata", {})

    # ── Confidence Score ────────────────────────────────────
    score = 0.0

    # Signal 1: Verification (40%)
    if state.get("verified", False):
        score += 0.40
    else:
        # Partial credit: ratio of valid citations
        violations = state.get("violations", [])
        invalid_count = len(state.get("invalid_citations", []))
        total_cited = sum(1 for v in violations if v.get("chunk_id"))
        if total_cited > 0 and invalid_count < total_cited:
            valid_ratio = (total_cited - invalid_count) / total_cited
            score += 0.40 * valid_ratio * 0.5

    # Signal 2: Violation quality (20%)
    violations = state.get("violations", [])
    cited_violations = [v for v in violations if v.get("chunk_id")]
    if len(cited_violations) >= 2:
        score += 0.20
    elif len(cited_violations) == 1:
        score += 0.10

    # Signal 3: Reranker scores (25%)
    reranked = state.get("reranked_results", [])
    if reranked:
        avg_score = sum(
            r.get("reranker_score", r.get("score", 0)) for r in reranked
        ) / len(reranked)
        score += 0.25 * min(avg_score, 1.0)

    # Signal 4: Source diversity (15%)
    source_count = 0
    if state.get("qdrant_results"):
        source_count += 1
    if state.get("postgres_results"):
        source_count += 1
    if state.get("neo4j_results"):
        source_count += 1
    score += 0.15 * (source_count / 3.0)

    confidence = round(min(score, 1.0), 3)

    # ── Build citations list from context chunks ────────────
    context_chunks = state.get("context_chunks", [])
    citations = []
    for chunk in context_chunks:
        citations.append({
            "chunk_id": chunk.get("chunk_id", ""),
            "section_id": chunk.get("section_id", ""),
            "act_id": chunk.get("act_id", ""),
            "section_number": chunk.get("section_number"),
            "section_title": chunk.get("section_title"),
            "relevance_score": chunk.get("reranker_score", chunk.get("score")),
        })

    elapsed = round((time.time() - start) * 1000, 1)
    meta["format_time_ms"] = elapsed
    meta["confidence_score"] = confidence
    meta["citation_count"] = len(citations)

    logger.info(
        f"Analyzer report formatted: confidence={confidence}, "
        f"verified={state.get('verified', False)}, "
        f"violations={len(violations)}"
    )

    return {
        "confidence_score": confidence,
        "processing_metadata": meta,
    }


# ══════════════════════════════════════════════════════════════
# Graph Builder & Invocation
# ══════════════════════════════════════════════════════════════


def build_analyzer_graph():
    """
    Build and compile the 6-node analyzer LangGraph StateGraph.

    Flow: extract → hybrid_retrieve → rerank → reason_violations
          → verify_citations → format_report → END
    """
    logger.info("Building Analyzer LangGraph pipeline...")

    graph = StateGraph(AnalyzerState)

    # Add nodes
    graph.add_node("extract", extract_node)
    graph.add_node("hybrid_retrieve", hybrid_retrieve_node)
    graph.add_node("rerank", rerank_node)
    graph.add_node("reason_violations", reason_violations_node)
    graph.add_node("verify_citations", verify_citations_node)
    graph.add_node("format_report", format_report_node)

    # Linear edges
    graph.set_entry_point("extract")
    graph.add_edge("extract", "hybrid_retrieve")
    graph.add_edge("hybrid_retrieve", "rerank")
    graph.add_edge("rerank", "reason_violations")
    graph.add_edge("reason_violations", "verify_citations")
    graph.add_edge("verify_citations", "format_report")
    graph.add_edge("format_report", END)

    compiled = graph.compile()
    logger.info("Analyzer LangGraph pipeline compiled successfully")
    return compiled


# Module-level singleton
_analyzer_graph = None


def get_analyzer_graph():
    """Get or create the singleton compiled analyzer graph."""
    global _analyzer_graph
    if _analyzer_graph is None:
        _analyzer_graph = build_analyzer_graph()
    return _analyzer_graph


async def ainvoke_analyzer_pipeline(
    document_text: str,
    provider: str = "groq",
    api_key: str = "",
) -> dict:
    """
    Invoke the full analyzer pipeline with an uploaded document.

    This is the main entry point for document analysis. Called by
    the analyze router.

    Args:
        document_text: Raw text of the uploaded legal document.
        provider: LLM provider (groq/grok/openai/ollama).
        api_key: User's API key for the provider (BYOK).

    Returns:
        Dict containing: summary, cause, parties, violations,
        recommended_actions, overall_assessment, citations,
        verified, confidence_score, processing_metadata.
    """
    start = time.time()
    graph = get_analyzer_graph()

    initial_state: AnalyzerState = {
        "document_text": document_text,
        "llm_provider": provider,
        "llm_api_key": api_key,
        "summary": "",
        "cause": "",
        "parties": [],
        "key_facts": [],
        "search_queries": [],
        "qdrant_results": [],
        "postgres_results": [],
        "neo4j_results": [],
        "rrf_results": [],
        "reranked_results": [],
        "context_chunks": [],
        "violations": [],
        "recommended_actions": [],
        "overall_assessment": "",
        "verified": False,
        "invalid_citations": [],
        "confidence_score": 0.0,
        "processing_metadata": {"start_time": time.time()},
        "error": None,
    }

    logger.info(
        f"Invoking analyzer pipeline: {len(document_text)} chars "
        f"(provider={provider})"
    )

    try:
        final_state = await graph.ainvoke(initial_state)

        elapsed = round((time.time() - start) * 1000, 1)
        metadata = final_state.get("processing_metadata", {})
        metadata["total_time_ms"] = elapsed

        # Build citations from context chunks
        context_chunks = final_state.get("context_chunks", [])
        citations = []
        for chunk in context_chunks:
            citations.append({
                "chunk_id": chunk.get("chunk_id", ""),
                "section_id": chunk.get("section_id", ""),
                "act_id": chunk.get("act_id", ""),
                "section_number": chunk.get("section_number"),
                "section_title": chunk.get("section_title"),
                "relevance_score": chunk.get(
                    "reranker_score", chunk.get("score")
                ),
            })

        result = {
            "summary": final_state.get("summary", ""),
            "cause": final_state.get("cause", ""),
            "parties": final_state.get("parties", []),
            "violations": final_state.get("violations", []),
            "recommended_actions": final_state.get("recommended_actions", []),
            "overall_assessment": final_state.get("overall_assessment", ""),
            "citations": citations,
            "verified": final_state.get("verified", False),
            "confidence_score": final_state.get("confidence_score", 0.0),
            "processing_metadata": metadata,
        }

        logger.info(
            f"Analyzer pipeline complete: {elapsed}ms, "
            f"violations={len(result['violations'])}, "
            f"verified={result['verified']}, "
            f"confidence={result['confidence_score']}"
        )

        return result

    except Exception as e:
        elapsed = round((time.time() - start) * 1000, 1)
        logger.error(f"Analyzer pipeline failed after {elapsed}ms: {e}")

        return {
            "summary": "",
            "cause": "",
            "parties": [],
            "violations": [],
            "recommended_actions": [],
            "overall_assessment": f"Analysis failed: {str(e)}",
            "citations": [],
            "verified": False,
            "confidence_score": 0.0,
            "processing_metadata": {
                "total_time_ms": elapsed,
                "error": str(e),
            },
        }
