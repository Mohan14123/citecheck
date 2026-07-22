"""
Ollama LLM Client for the Legislative Intelligence Platform.

Provides a synchronous HTTP client for calling Qwen3-30B-A3B via Ollama's
/api/generate endpoint. Includes intent-specific prompt templates (CHG-015)
for QA, compliance, and amendment queries.

All LLM inference runs on GPU (6GB VRAM reserved for the 30B model).
This module handles prompt construction, JSON parsing, and error recovery.

Usage:
    from backend.app.agents.reasoning import OllamaReasoner
    reasoner = OllamaReasoner()
    result = reasoner.generate(query, context_chunks, intent="qa")
"""

import json
import logging
import re
import time
from typing import Any, Optional

import httpx

from backend.app.config import get_settings, get_pipeline_config

logger = logging.getLogger(__name__)
settings = get_settings()


# ══════════════════════════════════════════════════════════════
# Prompt Templates (CHG-015: Answer-Type Prompt Routing)
# ══════════════════════════════════════════════════════════════

QA_SYSTEM_PROMPT = """You are a legal research assistant for Indian legislation. You answer questions ONLY based on the legal text provided below. You do NOT use any prior knowledge about the law.

RULES:
1. Answer ONLY from the provided legal sections. If the answer is not in the provided text, say "The provided sections do not contain information to answer this question."
2. Cite specific section IDs for every factual claim using the chunk_id values provided.
3. Quote relevant legal text when it directly answers the question.
4. Be precise and structured in your response.
5. Do NOT include chunk_ids like (sec_xxx) inside the answer text itself. ONLY put them in the citations array.

OUTPUT FORMAT (strict JSON):
{
  "answer": "Your detailed answer here...",
  "citations": [
    {"chunk_id": "exact_chunk_id_from_context", "quote": "relevant quoted text from the section"}
  ]
}"""

COMPLIANCE_SYSTEM_PROMPT = """You are a legal compliance analyst for Indian legislation. Extract compliance obligations, penalties, deadlines, and responsible authorities from the provided legal sections.

RULES:
1. Extract ONLY from the provided legal sections. Do NOT use prior knowledge.
2. Cite specific section IDs for every obligation, penalty, or authority.
3. Structure your response clearly with obligations, penalties, and deadlines.
4. Do NOT include chunk_ids like (sec_xxx) inside the answer text itself. ONLY put them in the citations array.

OUTPUT FORMAT (strict JSON):
{
  "answer": "Structured compliance analysis with obligations, penalties, deadlines, and authorities...",
  "citations": [
    {"chunk_id": "exact_chunk_id_from_context", "quote": "relevant legal text establishing the obligation or penalty"}
  ]
}"""

AMENDMENT_SYSTEM_PROMPT = """You are a legal historian analyzing amendment history for Indian legislation. Describe changes, substitutions, insertions, and deletions based on the provided legal sections.

RULES:
1. Analyze ONLY the provided legal sections. Do NOT use prior knowledge.
2. Cite specific section IDs for every change described.
3. Present changes chronologically if dates are available.
4. Do NOT include chunk_ids like (sec_xxx) inside the answer text itself. ONLY put them in the citations array.

OUTPUT FORMAT (strict JSON):
{
  "answer": "Chronological description of amendments and changes...",
  "citations": [
    {"chunk_id": "exact_chunk_id_from_context", "quote": "relevant text showing the amendment"}
  ]
}"""

RETRY_SYSTEM_PROMPT = """Your previous response contained citations that do NOT exist in the provided context. This is unacceptable.

INVALID CITATIONS YOU USED: {invalid_ids}

You MUST only cite chunk_ids from the AVAILABLE CONTEXT below. Re-read the context carefully and provide a corrected answer.

CRITICAL: Only use chunk_id values that appear in the context sections below. Do NOT fabricate or guess chunk_ids."""

PROMPT_MAP = {
    "qa": QA_SYSTEM_PROMPT,
    "compliance": COMPLIANCE_SYSTEM_PROMPT,
    "amendment": AMENDMENT_SYSTEM_PROMPT,
    "search": QA_SYSTEM_PROMPT,  # Search falls back to QA prompt
}


def _build_context_block(context_chunks: list[dict]) -> str:
    """
    Build the context block from retrieved chunks.

    Each chunk is formatted with its ID and text so the LLM can
    reference specific chunk_ids in its citations.
    """
    if not context_chunks:
        return "No legal sections were retrieved for this query."
        
    pipeline_cfg = get_pipeline_config()
    optimize = pipeline_cfg.get("output", {}).get("enable_context_optimization", False)

    blocks = []
    for i, chunk in enumerate(context_chunks, 1):
        chunk_id = chunk.get("chunk_id", f"chunk_{i}")
        section_id = chunk.get("section_id", "")
        act_id = chunk.get("act_id", "")
        section_number = chunk.get("section_number", "")
        section_title = chunk.get("section_title", "")
        chapter = chunk.get("chapter", "")
        text = chunk.get("text", "")
        
        # Context optimization (CHG-010)
        if optimize and len(text) > 2500:
            text = text[:2500] + "\n... [Text truncated for optimization]"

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
        if chapter:
            header += f"\nchapter: {chapter}"

        blocks.append(f"{header}\n---\n{text}\n")

    return "\n".join(blocks)


def _extract_json(text: str) -> Optional[dict]:
    """
    Extract JSON from LLM response text.

    Handles cases where the LLM wraps JSON in markdown code blocks
    or includes extra text before/after the JSON.
    """
    # Try direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try extracting from markdown code block
    code_block_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", text, re.DOTALL)
    if code_block_match:
        try:
            return json.loads(code_block_match.group(1))
        except json.JSONDecodeError:
            pass

    # Try finding first { ... } block
    brace_match = re.search(r"\{.*\}", text, re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    return None


class OllamaReasoner:
    """
    Synchronous Ollama client for Qwen3-30B-A3B reasoning.

    Calls the Ollama HTTP API to generate structured JSON answers
    with citations from retrieved legal context.
    """

    def __init__(self):
        """Initialize with settings from config."""
        pipeline_cfg = get_pipeline_config()
        gen_cfg = pipeline_cfg.get("generation", {})

        self.model = gen_cfg.get("llm_model", settings.MAIN_MODEL)
        self.num_ctx = gen_cfg.get("num_ctx", 8192)
        self.temperature = gen_cfg.get("temperature", 0.3)
        self.thinking = gen_cfg.get("thinking", False)
        self.base_url = settings.OLLAMA_BASE_URL

        logger.info(
            f"OllamaReasoner initialized: model={self.model}, "
            f"num_ctx={self.num_ctx}, temp={self.temperature}"
        )

    async def generate(
        self,
        query: str,
        context_chunks: list[dict],
        intent: str = "qa",
        retry_context: Optional[dict] = None,
    ) -> dict[str, Any]:
        """
        Generate a structured answer from the LLM.

        Args:
            query: The user's original question.
            context_chunks: List of retrieved chunk dicts (each with chunk_id, text, etc.).
            intent: Query intent for prompt routing ("qa", "compliance", "amendment").
            retry_context: If retrying, contains {"invalid_ids": [...]} for the retry prompt.

        Returns:
            Dict with keys: answer (str), citations (list[dict]), raw_response (str),
            model (str), generation_time_ms (float).
        """
        # Build system prompt based on intent (CHG-015)
        system_prompt = PROMPT_MAP.get(intent, QA_SYSTEM_PROMPT)

        # If retrying, prepend the retry reprimand
        if retry_context and retry_context.get("invalid_ids"):
            retry_msg = RETRY_SYSTEM_PROMPT.format(
                invalid_ids=", ".join(retry_context["invalid_ids"])
            )
            system_prompt = retry_msg + "\n\n" + system_prompt

        # Build context block
        context_block = _build_context_block(context_chunks)

        # Build the full prompt
        full_prompt = (
            f"{system_prompt}\n\n"
            f"=== LEGAL CONTEXT ===\n{context_block}\n"
            f"=== END CONTEXT ===\n\n"
            f"QUESTION: {query}\n\n"
            f"Respond with valid JSON only."
        )

        # Call Ollama
        try:
            start = time.time()

            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": full_prompt,
                        "stream": False,
                        "format": "json",
                        "options": {
                            "num_ctx": self.num_ctx,
                            "temperature": self.temperature,
                        },
                    },
                )
                response.raise_for_status()

            elapsed_ms = round((time.time() - start) * 1000, 1)
            result = response.json()
            raw_text = result.get("response", "")

            logger.info(
                f"Ollama generation: {len(raw_text)} chars in {elapsed_ms}ms "
                f"(model={self.model})"
            )

        except httpx.TimeoutException:
            logger.error("Ollama request timed out (120s)")
            return {
                "answer": "The LLM request timed out. Please try again.",
                "citations": [],
                "raw_response": "",
                "model": self.model,
                "generation_time_ms": 0,
                "error": "timeout",
            }
        except Exception as e:
            logger.error(f"Ollama request failed: {e}")
            return {
                "answer": f"LLM generation failed: {str(e)}",
                "citations": [],
                "raw_response": "",
                "model": self.model,
                "generation_time_ms": 0,
                "error": str(e),
            }

        # Parse JSON from response
        parsed = _extract_json(raw_text)

        if parsed:
            answer = parsed.get("answer", "")
            citations = parsed.get("citations", [])

            # Normalize citations to ensure they have chunk_id
            normalized_citations = []
            for c in citations:
                if isinstance(c, dict) and c.get("chunk_id"):
                    normalized_citations.append(
                        {
                            "chunk_id": c["chunk_id"],
                            "quote": c.get("quote", ""),
                        }
                    )
                elif isinstance(c, str):
                    normalized_citations.append(
                        {
                            "chunk_id": c,
                            "quote": "",
                        }
                    )

            return {
                "answer": answer,
                "citations": normalized_citations,
                "raw_response": raw_text,
                "model": self.model,
                "generation_time_ms": elapsed_ms,
            }
        else:
            # JSON parsing failed — return raw text as answer with no citations
            logger.warning("Failed to parse JSON from LLM response, using raw text")
            return {
                "answer": raw_text.strip(),
                "citations": [],
                "raw_response": raw_text,
                "model": self.model,
                "generation_time_ms": elapsed_ms,
                "error": "json_parse_failed",
            }

    async def classify_intent(self, query: str) -> str:
        """
        Classify query intent using the LLM.

        Calls Qwen3-30B with a lightweight classification prompt.
        Returns one of: "qa", "compliance", "amendment", "search".
        """
        prompt = (
            "Classify the following legal query into exactly one category.\n"
            "Categories:\n"
            '- "qa" — General legal question or explanation request\n'
            '- "compliance" — Asking about obligations, penalties, deadlines, or regulatory requirements\n'
            '- "amendment" — Asking about changes, modifications, or history of a legal provision\n'
            '- "search" — Simple search for a specific section or term\n\n'
            f"Query: {query}\n\n"
            'Respond with ONLY the category name in lowercase (e.g., "qa"). No other text.'
        )

        try:
            start = time.time()
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "num_ctx": 512,
                            "temperature": 0.1,
                        },
                    },
                )
                response.raise_for_status()

            result = response.json()
            raw = result.get("response", "").strip().lower().strip("\"'")
            elapsed = round((time.time() - start) * 1000, 1)

            logger.info(f"Intent classification: '{raw}' in {elapsed}ms")

            # Validate and normalize
            valid_intents = {"qa", "compliance", "amendment", "search"}
            if raw in valid_intents:
                return raw

            # Fuzzy matching
            for intent in valid_intents:
                if intent in raw:
                    return intent

            logger.warning(f"Unknown intent '{raw}', defaulting to 'qa'")
            return "qa"

        except Exception as e:
            logger.error(f"Intent classification failed: {e}, defaulting to 'qa'")
            return "qa"

    async def rewrite_query(self, query: str, intent: str) -> str:
        """
        Rewrite a user query into an optimized retrieval query (CHG-006).

        Expands the query with legal terminology and removes ambiguity
        to improve retrieval recall.
        """
        prompt = (
            "You are a legal search query optimizer. Rewrite the following user query "
            "into an optimized search query that uses precise legal terminology.\n\n"
            "Rules:\n"
            "1. Expand abbreviations and colloquial terms into formal legal language.\n"
            "2. Add relevant legal keywords that would improve retrieval.\n"
            "3. Keep the rewritten query concise (under 50 words).\n"
            "4. Return ONLY the rewritten query text. No explanation.\n\n"
            f"Intent: {intent}\n"
            f"Original query: {query}\n\n"
            "Rewritten query:"
        )

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "num_ctx": 512,
                            "temperature": 0.2,
                        },
                    },
                )
                response.raise_for_status()

            result = response.json()
            rewritten = result.get("response", "").strip()

            if rewritten and len(rewritten) < 500:
                logger.info(f"Query rewritten: '{query}' → '{rewritten}'")
                return rewritten

            logger.warning(
                "Query rewriting produced empty/oversized result, using original"
            )
            return query

        except Exception as e:
            logger.error(f"Query rewriting failed: {e}, using original query")
            return query


# Module-level singleton
_reasoner: Optional[OllamaReasoner] = None


def get_reasoner() -> OllamaReasoner:
    """Get or create the singleton Ollama reasoner."""
    global _reasoner
    if _reasoner is None:
        _reasoner = OllamaReasoner()
    return _reasoner
