"""
Tests for backend.app.agents.reasoning — Reasoner agent.

Tests JSON extraction, context block building, and the generate method
with mocked Ollama HTTP responses.
"""

import pytest
import json
from unittest.mock import patch, MagicMock, AsyncMock


from backend.app.agents.reasoning import (
    _build_context_block,
    Reasoner,
    PROMPT_MAP,
)
from backend.app.llm.llm_client import extract_json


class TestExtractJson:
    """Test JSON extraction from various LLM output formats."""

    def test_direct_json(self):
        text = '{"answer": "test", "citations": []}'
        result = extract_json(text)
        assert result == {"answer": "test", "citations": []}

    def test_markdown_json_block(self):
        text = '```json\n{"answer": "test", "citations": []}\n```'
        result = extract_json(text)
        assert result == {"answer": "test", "citations": []}

    def test_markdown_code_block_no_lang(self):
        text = '```\n{"answer": "hello", "citations": []}\n```'
        result = extract_json(text)
        assert result == {"answer": "hello", "citations": []}

    def test_json_with_surrounding_text(self):
        text = 'Here is the answer:\n{"answer": "test", "citations": []}\nDone.'
        result = extract_json(text)
        assert result is not None
        assert result["answer"] == "test"

    def test_no_json_returns_none(self):
        text = "This is plain text with no JSON at all."
        result = extract_json(text)
        assert result is None

    def test_complex_json_with_citations(self):
        text = json.dumps(
            {
                "answer": "Section 185 prohibits loans to directors.",
                "citations": [
                    {"chunk_id": "c1", "quote": "No company shall..."},
                    {"chunk_id": "c2", "quote": "Any loan..."},
                ],
            }
        )
        result = extract_json(text)
        assert len(result["citations"]) == 2
        assert result["citations"][0]["chunk_id"] == "c1"

    def test_invalid_json_returns_none(self):
        text = '{"answer": "broken", "citations": [}'
        result = extract_json(text)
        assert result is None


class TestBuildContextBlock:
    """Test context block formatting for the LLM prompt."""

    def test_empty_chunks(self):
        result = _build_context_block([])
        assert "No legal sections" in result

    def test_single_chunk(self):
        chunks = [
            {
                "chunk_id": "c1",
                "section_id": "s1",
                "act_id": "companies_act",
                "section_number": "185",
                "section_title": "Loans",
                "chapter": "XII",
                "text": "Legal text here.",
            }
        ]
        result = _build_context_block(chunks)
        assert "chunk_id: c1" in result
        assert "section_number: 185" in result
        assert "Legal text here." in result
        assert "[SECTION 1]" in result

    def test_multiple_chunks_numbered(self, sample_context_chunks):
        result = _build_context_block(sample_context_chunks)
        assert "[SECTION 1]" in result
        assert "[SECTION 2]" in result
        assert "[SECTION 6]" in result

    def test_missing_metadata_handled(self):
        """Chunks with missing fields should still work."""
        chunks = [{"chunk_id": "c1", "text": "Some text"}]
        result = _build_context_block(chunks)
        assert "chunk_id: c1" in result
        assert "Some text" in result


class TestPromptMap:
    """Verify prompt map covers all intents."""

    def test_all_intents_have_prompts(self):
        for intent in ["qa", "compliance", "amendment", "search"]:
            assert intent in PROMPT_MAP
            assert len(PROMPT_MAP[intent]) > 50  # Non-trivial prompt

    def test_prompts_require_json_output(self):
        for intent, prompt in PROMPT_MAP.items():
            assert "JSON" in prompt or "json" in prompt


class TestReasonerGenerate:
    """Test the generate method with mocked LLMClient."""

    @pytest.mark.asyncio
    @patch("backend.app.agents.reasoning.get_llm_client")
    async def test_successful_generation(self, mock_get_llm_client):
        """Mock a successful Ollama response with valid JSON."""
        mock_llm_client = AsyncMock()
        mock_llm_client.chat_completion.return_value = {
            "content": "",
            "parsed": {
                "answer": "Section 185 prohibits...",
                "citations": [{"chunk_id": "c1", "quote": "No company..."}],
            },
            "model": "test-model",
            "provider": "groq",
            "usage": {},
            "generation_time_ms": 100,
        }
        mock_get_llm_client.return_value = mock_llm_client

        reasoner = Reasoner()
        result = await reasoner.generate(
            query="What is section 185?",
            context_chunks=[{"chunk_id": "c1", "text": "Legal text"}],
            intent="qa",
        )

        assert result["answer"] == "Section 185 prohibits..."
        assert len(result["citations"]) == 1
        assert result["citations"][0]["chunk_id"] == "c1"
        assert isinstance(result["model"], str) and len(result["model"]) > 0

    @pytest.mark.asyncio
    @patch("backend.app.agents.reasoning.get_llm_client")
    async def test_json_parse_failure_returns_raw(self, mock_get_llm_client):
        """When LLM doesn't return valid JSON, raw text becomes the answer."""
        mock_llm_client = AsyncMock()
        mock_llm_client.chat_completion.return_value = {
            "content": "This is not JSON, just plain text answer.",
            "parsed": None,
            "model": "test-model",
            "provider": "groq",
            "usage": {},
            "generation_time_ms": 100,
        }
        mock_get_llm_client.return_value = mock_llm_client

        reasoner = Reasoner()
        result = await reasoner.generate(
            query="test",
            context_chunks=[{"chunk_id": "c1", "text": "text"}],
        )

        assert "This is not JSON" in result["answer"]
        assert result["citations"] == []
        assert result["error"] == "json_parse_failed"

    @pytest.mark.asyncio
    @patch("backend.app.agents.reasoning.get_llm_client")
    async def test_retry_context_adds_reprimand(self, mock_get_llm_client):
        """Retry context should prepend the reprimand prompt."""
        mock_llm_client = AsyncMock()
        mock_llm_client.chat_completion.return_value = {
            "content": "",
            "parsed": {"answer": "Corrected answer", "citations": []},
            "model": "test-model",
            "provider": "groq",
            "usage": {},
            "generation_time_ms": 100,
        }
        mock_get_llm_client.return_value = mock_llm_client

        reasoner = Reasoner()
        await reasoner.generate(
            query="test",
            context_chunks=[{"chunk_id": "c1", "text": "text"}],
            retry_context={"invalid_ids": ["FAKE_ID"]},
        )

        # Verify the prompt sent to LLM contained the retry reprimand
        call_args = mock_llm_client.chat_completion.call_args
        # chat_completion is called with kwargs
        messages = call_args[1].get("messages", [])
        system_prompt = messages[0]["content"] if messages else ""
        assert "INVALID CITATIONS" in system_prompt
        assert "FAKE_ID" in system_prompt

    @pytest.mark.asyncio
    @patch("backend.app.agents.reasoning.get_llm_client")
    async def test_timeout_handled(self, mock_get_llm_client):
        """Timeout returns a safe error result."""
        mock_llm_client = AsyncMock()
        mock_llm_client.chat_completion.return_value = {
            "content": "",
            "parsed": None,
            "model": "test-model",
            "provider": "groq",
            "usage": {},
            "generation_time_ms": 100,
            "error": "timeout",
        }
        mock_get_llm_client.return_value = mock_llm_client

        reasoner = Reasoner()
        result = await reasoner.generate(
            query="test",
            context_chunks=[{"chunk_id": "c1", "text": "t"}],
        )

        assert "timed out" in result.get("answer", "").lower() or "error" in result.get("answer", "").lower()
        assert result["citations"] == []
        assert result["error"] == "timeout"
