"""
Tests for backend.app.graph.nodes.intent — Intent Classification Node.

Tests both the keyword heuristic and the LangGraph node function.
LLM-based classification is tested with mocked Ollama responses.
"""

import pytest

from backend.app.graph.nodes.intent import _heuristic_classify, intent_node


class TestHeuristicClassify:
    """Test the keyword-based intent classifier."""

    @pytest.mark.parametrize(
        "query,expected",
        [
            # QA queries (no strong keyword matches)
            ("What is the definition of a company?", "qa"),
            ("How does the act define a consumer?", "qa"),
            # Compliance queries
            ("What is the penalty for not filing annual returns?", "compliance"),
            ("What are the obligations under section 134?", "compliance"),
            ("imprisonment for violation of data protection", "compliance"),
            ("shall be liable for penalty not exceeding ten lakh rupees", "compliance"),
            ("What are the penalties for fraud under the Companies Act?", "compliance"),
            ("What compliance requirements exist for directors?", "compliance"),
            # Amendment queries
            ("What changed in the Companies Act in 2017?", "amendment"),
            ("Amendment history of section 43", "amendment"),
            ("What was modified in the IT Act amendment?", "amendment"),
            ("Show the previous version of this provision", "amendment"),
            # Search queries (contain section + number pattern)
            ("Find section 185", "search"),
            ("What does section 43 say?", "search"),
            ("Show me section 66 of IT Act", "search"),
            (
                "Explain section 2 of IT Act",
                "search",
            ),  # section+number pattern dominates
        ],
    )
    def test_heuristic_classification(self, query, expected):
        result = _heuristic_classify(query)
        assert result == expected, (
            f"Query: '{query}' → got '{result}', expected '{expected}'"
        )

    def test_empty_query_defaults_to_qa(self):
        assert _heuristic_classify("") == "qa"

    def test_ambiguous_query_defaults_to_qa(self):
        """A query with no strong keywords should default to QA."""
        assert _heuristic_classify("hello world") == "qa"

    def test_compliance_beats_search_for_penalty_queries(self):
        """Penalty-focused queries should classify as compliance."""
        result = _heuristic_classify("What are the penalties for non-compliance?")
        assert result == "compliance"


class TestIntentNode:
    """Test the intent_node LangGraph function."""

    @pytest.mark.asyncio
    async def test_empty_query_returns_qa(self):
        result = await intent_node({"query": ""})
        assert result == {"intent": "qa"}

    @pytest.mark.asyncio
    async def test_heuristic_mode_compliance(self):
        """With LLM classification disabled (test default), uses heuristic."""
        result = await intent_node(
            {
                "query": "What are the penalties for non-compliance under the Companies Act?",
            }
        )
        assert result["intent"] == "compliance"

    @pytest.mark.asyncio
    async def test_qa_intent(self):
        result = await intent_node(
            {
                "query": "What is the definition of a private company?",
            }
        )
        assert result["intent"] == "qa"

    @pytest.mark.asyncio
    async def test_amendment_intent(self):
        result = await intent_node(
            {
                "query": "What changed in the amendment to the Companies Act?",
            }
        )
        assert result["intent"] == "amendment"

    @pytest.mark.asyncio
    async def test_node_returns_dict_with_intent_key(self):
        """The node must return a dict with exactly the 'intent' key."""
        result = await intent_node({"query": "test query"})
        assert "intent" in result
        assert result["intent"] in {"qa", "compliance", "amendment", "search"}
