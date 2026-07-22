"""
Intent Classification Node for LangGraph Pipeline.

Classifies user queries into one of: qa, compliance, amendment, search.
Supports two modes (toggled via config.yaml):
  1. LLM-based classification (default) — calls Qwen3-30B for accurate routing.
  2. Keyword heuristic fallback — instant, no LLM call.

CHG-003: Intent Classification
"""

import logging
import re
import time

from backend.app.config import get_pipeline_config
from backend.app.graph.state import PipelineState

logger = logging.getLogger(__name__)


# ── Keyword Heuristic Patterns ────────────────────────────────

COMPLIANCE_KEYWORDS = {
    "comply",
    "compliance",
    "obligation",
    "obligatory",
    "mandatory",
    "penalty",
    "penalties",
    "fine",
    "fines",
    "punish",
    "punishment",
    "deadline",
    "time limit",
    "within days",
    "imprisonment",
    "liable",
    "liability",
    "contravention",
    "violation",
    "offence",
    "offense",
    "regulatory",
    "requirement",
    "shall be punishable",
    "shall be liable",
    "not exceeding",
    "rupees",
}

AMENDMENT_KEYWORDS = {
    "amend",
    "amendment",
    "amended",
    "amendments",
    "change",
    "changed",
    "changes",
    "modify",
    "modified",
    "modification",
    "substituted",
    "substitution",
    "inserted",
    "insertion",
    "deleted",
    "deletion",
    "omitted",
    "omission",
    "history",
    "historical",
    "evolution",
    "previous version",
    "repealed",
    "repeal",
    "superseded",
}

SEARCH_KEYWORDS = {
    "find",
    "search",
    "look up",
    "locate",
    "section number",
    "section",
    "clause",
    "what does section",
    "show me section",
}


def _heuristic_classify(query: str) -> str:
    """
    Classify query intent using keyword matching.

    Fast fallback when LLM-based classification is disabled.
    """
    query_lower = query.lower()
    query_words = set(re.findall(r"\b\w+\b", query_lower))

    # Score each category by keyword overlap
    compliance_score = len(query_words & COMPLIANCE_KEYWORDS)
    amendment_score = len(query_words & AMENDMENT_KEYWORDS)
    search_score = len(query_words & SEARCH_KEYWORDS)

    # Check for phrase patterns
    if re.search(r"section\s+\d+", query_lower):
        search_score += 2

    if any(
        phrase in query_lower
        for phrase in [
            "what is the penalty",
            "what are the penalties",
            "what are the obligations",
            "compliance requirements",
            "shall be punishable",
            "shall be liable",
        ]
    ):
        compliance_score += 3

    if any(
        phrase in query_lower
        for phrase in [
            "how has",
            "how was",
            "what changed",
            "amendment history",
            "previous version",
            "was amended",
            "was modified",
        ]
    ):
        amendment_score += 3

    # Pick highest score; default to "qa"
    scores = {
        "compliance": compliance_score,
        "amendment": amendment_score,
        "search": search_score,
    }

    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best

    return "qa"


async def intent_node(state: PipelineState) -> dict:
    """
    LangGraph node: Classify query intent.

    Default behavior: Uses LLM-based classification (Qwen3-30B).
    Fallback: Keyword heuristic when LLM classification is disabled
    via config.yaml → query.enable_intent_classification: false.

    Updates state with:
        - intent: "qa" | "compliance" | "amendment" | "search"
    """
    query = state.get("query", "")
    start = time.time()

    if not query.strip():
        logger.warning("Empty query received, defaulting to 'qa'")
        return {"intent": "qa"}

    # Read config toggle
    pipeline_cfg = get_pipeline_config()
    query_cfg = pipeline_cfg.get("query", {})
    use_llm = query_cfg.get("enable_intent_classification", True)

    if use_llm:
        # LLM-based classification (default per user preference)
        try:
            from backend.app.agents.reasoning import get_reasoner

            reasoner = get_reasoner()
            intent = await reasoner.classify_intent(query)
        except Exception as e:
            logger.error(
                f"LLM intent classification failed: {e}, falling back to heuristic"
            )
            intent = _heuristic_classify(query)
    else:
        # Keyword heuristic fallback
        intent = _heuristic_classify(query)

    elapsed = round((time.time() - start) * 1000, 1)
    logger.info(
        f"Intent classified: '{intent}' for query '{query[:80]}...' "
        f"({'LLM' if use_llm else 'heuristic'}, {elapsed}ms)"
    )

    return {"intent": intent}
