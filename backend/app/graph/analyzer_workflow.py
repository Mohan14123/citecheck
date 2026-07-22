import json
import logging
import time
from typing import Any, Dict, List, Optional, TypedDict

import httpx
from langgraph.graph import END, StateGraph

from backend.app.config import get_settings
from backend.app.retrieval.qdrant_search import qdrant_search

logger = logging.getLogger(__name__)

class AnalyzerState(TypedDict):
    document_text: str
    summary: str
    cause: str
    key_facts: str
    retrieved_chunks: List[Dict[str, Any]]
    violations: List[Dict[str, Any]]
    processing_metadata: Dict[str, Any]
    error: Optional[str]

async def call_llm(prompt: str, system_prompt: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.MAIN_MODEL,
                "prompt": f"{system_prompt}\n\n{prompt}",
                "stream": False,
                "format": "json",
                "options": {"num_ctx": 8192, "temperature": 0.2}
            }
        )
        response.raise_for_status()
        return response.json()

async def extract_node(state: AnalyzerState) -> dict:
    start = time.time()
    system_prompt = "You are a legal document analyzer. Summarize the document, identify the primary legal cause or issue, and list key facts that might violate Indian laws."
    prompt = f"""
DOCUMENT:
{state['document_text']}

Respond in strict JSON format:
{{
  "summary": "Simplified chunks of sentences summarizing the document",
  "cause": "Primary cause or legal issue",
  "key_facts": "A single search query string containing the most important facts to look up in law databases."
}}
"""
    try:
        result = await call_llm(prompt, system_prompt)
        data = json.loads(result.get("response", "{}"))
    except Exception as e:
        logger.error(f"Extract node LLM error: {e}")
        data = {"summary": "Failed to parse", "cause": "Unknown", "key_facts": state['document_text'][:200]}
    
    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["extract_time_ms"] = elapsed
    
    return {
        "summary": data.get("summary", ""),
        "cause": data.get("cause", ""),
        "key_facts": data.get("key_facts", ""),
        "processing_metadata": meta
    }

async def retrieve_node(state: AnalyzerState) -> dict:
    start = time.time()
    query = state.get("key_facts", "") or state.get("document_text", "")[:500]
    
    try:
        results = await qdrant_search(query, top_k=10)
    except Exception as e:
        logger.error(f"Retrieval error: {e}")
        results = []

    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["retrieval_time_ms"] = elapsed
    meta["retrieved_chunks_count"] = len(results)
    
    return {
        "retrieved_chunks": [r.model_dump() for r in results],
        "processing_metadata": meta
    }

async def analyze_node(state: AnalyzerState) -> dict:
    start = time.time()
    
    context_blocks = []
    for i, c in enumerate(state.get("retrieved_chunks", [])):
        context_blocks.append(f"[SECTION {i+1}]\nact_id: {c.get('act_id')}\nsection_number: {c.get('section_number')}\ntext: {c.get('text')}")
    context_text = "\n\n".join(context_blocks)

    system_prompt = "You are a legal auditor. Compare the provided document against the retrieved legal sections. Identify any specific legal violations."
    prompt = f"""
=== RETRIEVED LEGAL SECTIONS ===
{context_text}
=== END SECTIONS ===

=== DOCUMENT ===
{state['document_text']}
=== END DOCUMENT ===

Based ONLY on the retrieved sections, identify any violations present in the document.
Respond in strict JSON format:
{{
  "violations": [
    {{
      "act_id": "act identifier from section (e.g. companies_act_2013)",
      "section": "section number from section (e.g. 185)",
      "reason": "Why it is violated based on the document facts",
      "penalty": "What is the penalty mentioned in the section (if any, else 'Not specified')"
    }}
  ]
}}
"""
    try:
        result = await call_llm(prompt, system_prompt)
        data = json.loads(result.get("response", "{}"))
        violations = data.get("violations", [])
    except Exception as e:
        logger.error(f"Analyze node LLM error: {e}")
        violations = []
        
    elapsed = round((time.time() - start) * 1000, 1)
    meta = state.get("processing_metadata", {})
    meta["analyze_time_ms"] = elapsed
    
    return {
        "violations": violations,
        "processing_metadata": meta
    }

workflow = StateGraph(AnalyzerState)
workflow.add_node("extract", extract_node)
workflow.add_node("retrieve", retrieve_node)
workflow.add_node("analyze", analyze_node)

workflow.add_edge("extract", "retrieve")
workflow.add_edge("retrieve", "analyze")
workflow.add_edge("analyze", END)

workflow.set_entry_point("extract")
analyzer_app = workflow.compile()

async def ainvoke_analyzer_pipeline(document_text: str) -> dict:
    initial_state = {
        "document_text": document_text,
        "summary": "",
        "cause": "",
        "key_facts": "",
        "retrieved_chunks": [],
        "violations": [],
        "processing_metadata": {},
        "error": None
    }
    return await analyzer_app.ainvoke(initial_state)
