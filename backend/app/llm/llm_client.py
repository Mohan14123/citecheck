"""
Unified Multi-Provider LLM Client for the Legislative Intelligence Platform.

BYOK (Bring Your Own Key) architecture — each user provides their own API key.
All 4 providers use the same OpenAI-compatible `/v1/chat/completions` format,
so this is a single client that just swaps the base URL and API key.

Supported providers:
    - groq:   Groq Cloud (FREE tier — Llama 4 Scout 17B)
    - grok:   xAI Grok API (grok-3-mini)
    - openai: OpenAI API (gpt-4o-mini)
    - ollama: Local Ollama server (any model)

Usage:
    from backend.app.llm.llm_client import get_llm_client
    client = get_llm_client()
    result = await client.chat_completion(
        messages=[{"role": "system", "content": "..."}, {"role": "user", "content": "..."}],
        provider="groq",
        api_key="gsk_xxx...",
        json_mode=True,
    )
"""

import json
import logging
import re
import time
from typing import Any, Optional

import httpx

from backend.app.config import get_pipeline_config

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════
# Provider Configuration
# ══════════════════════════════════════════════════════════════

PROVIDER_CONFIG: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "max_tokens": 4096,
        "supports_json_mode": True,
    },
    "grok": {
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-3-mini",
        "max_tokens": 4096,
        "supports_json_mode": True,
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "max_tokens": 4096,
        "supports_json_mode": True,
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "default_model": "qwen2.5:3b",
        "max_tokens": 4096,
        "supports_json_mode": True,
    },
}


def get_provider_config(provider: str) -> dict[str, Any]:
    """Get configuration for a specific provider."""
    if provider not in PROVIDER_CONFIG:
        raise ValueError(
            f"Unknown provider '{provider}'. "
            f"Supported: {', '.join(PROVIDER_CONFIG.keys())}"
        )
    return PROVIDER_CONFIG[provider]


# ══════════════════════════════════════════════════════════════
# JSON Extraction Utility
# ══════════════════════════════════════════════════════════════


def extract_json(text: str) -> Optional[dict]:
    """
    Extract JSON from LLM response text.

    Handles cases where the LLM wraps JSON in markdown code blocks
    or includes extra text before/after the JSON.
    """
    if not text:
        return None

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


# ══════════════════════════════════════════════════════════════
# Unified LLM Client
# ══════════════════════════════════════════════════════════════


class UnifiedLLMClient:
    """
    Multi-provider LLM client using OpenAI-compatible chat completions.

    All providers (Groq, Grok, OpenAI, Ollama) expose the same API format:
        POST /v1/chat/completions
        Authorization: Bearer <api_key>

    The client routes to the correct provider's base URL based on the
    `provider` parameter. API keys are passed per-request (BYOK).
    """

    def __init__(self):
        """Initialize the client. No API keys stored — they come per-request."""
        pipeline_cfg = get_pipeline_config()
        gen_cfg = pipeline_cfg.get("generation", {})
        self._default_provider = gen_cfg.get("default_provider", "groq")
        self._default_model = gen_cfg.get("default_model", "")
        self._default_temperature = gen_cfg.get("temperature", 0.3)
        self._default_max_tokens = gen_cfg.get("max_tokens", 4096)

        logger.info(
            f"UnifiedLLMClient initialized: default_provider={self._default_provider}"
        )

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        json_mode: bool = False,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Send a chat completion request to the specified LLM provider.

        Args:
            messages: List of message dicts [{role, content}].
            provider: LLM provider (groq/grok/openai/ollama). Falls back to config default.
            api_key: API key for the provider. Required for cloud providers.
            model: Model name override. Falls back to provider default.
            json_mode: If True, request JSON response format.
            temperature: Sampling temperature. Falls back to config default.
            max_tokens: Max output tokens. Falls back to config default.

        Returns:
            Dict with keys:
                content: str (raw response text)
                parsed: Optional[dict] (parsed JSON if json_mode)
                model: str (model used)
                provider: str (provider used)
                usage: dict (token counts if available)
                generation_time_ms: float
        """
        # Resolve provider and config
        provider = provider or self._default_provider
        config = get_provider_config(provider)

        base_url = config["base_url"]
        model = model or self._default_model or config["default_model"]
        temperature = temperature if temperature is not None else self._default_temperature
        max_tokens = max_tokens or self._default_max_tokens or config["max_tokens"]

        # Validate API key for cloud providers
        if provider != "ollama" and not api_key:
            raise ValueError(
                f"API key required for provider '{provider}'. "
                f"Please configure your API key in the Settings panel."
            )

        # Build request body
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_mode and config.get("supports_json_mode", True):
            body["response_format"] = {"type": "json_object"}

        # Build headers
        headers = {
            "Content-Type": "application/json",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        # Make the request
        url = f"{base_url}/chat/completions"
        start = time.time()

        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(url, json=body, headers=headers)

            elapsed_ms = round((time.time() - start) * 1000, 1)

            # Handle errors
            if response.status_code == 401:
                raise ValueError(
                    f"Authentication failed for provider '{provider}'. "
                    f"Please check your API key."
                )
            elif response.status_code == 429:
                raise ValueError(
                    f"Rate limit exceeded for provider '{provider}'. "
                    f"Please wait and try again."
                )
            elif response.status_code >= 400:
                error_detail = response.text[:500]
                raise ValueError(
                    f"Provider '{provider}' returned error {response.status_code}: "
                    f"{error_detail}"
                )

            result = response.json()

        except httpx.TimeoutException:
            elapsed_ms = round((time.time() - start) * 1000, 1)
            logger.error(f"LLM request timed out after {elapsed_ms}ms ({provider}/{model})")
            return {
                "content": "",
                "parsed": None,
                "model": model,
                "provider": provider,
                "usage": {},
                "generation_time_ms": elapsed_ms,
                "error": "timeout",
            }
        except ValueError:
            raise  # Re-raise auth/rate-limit errors
        except Exception as e:
            elapsed_ms = round((time.time() - start) * 1000, 1)
            logger.error(f"LLM request failed: {e} ({provider}/{model})")
            return {
                "content": "",
                "parsed": None,
                "model": model,
                "provider": provider,
                "usage": {},
                "generation_time_ms": elapsed_ms,
                "error": str(e),
            }

        # Extract content from the response
        choices = result.get("choices", [])
        content = ""
        if choices:
            message = choices[0].get("message", {})
            content = message.get("content", "")

        usage = result.get("usage", {})

        logger.info(
            f"LLM response: {len(content)} chars in {elapsed_ms}ms "
            f"(provider={provider}, model={model}, "
            f"tokens={usage.get('total_tokens', '?')})"
        )

        # Parse JSON if requested
        parsed = None
        if json_mode and content:
            parsed = extract_json(content)
            if parsed is None:
                logger.warning(
                    f"JSON mode was requested but parsing failed for {provider}/{model}"
                )

        return {
            "content": content,
            "parsed": parsed,
            "model": model,
            "provider": provider,
            "usage": usage,
            "generation_time_ms": elapsed_ms,
        }

    async def quick_completion(
        self,
        prompt: str,
        system_prompt: str = "",
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> dict[str, Any]:
        """
        Convenience wrapper for simple single-turn completions.

        Builds the messages list from system_prompt + prompt and calls
        chat_completion. Useful for classification, extraction, and
        other lightweight LLM tasks.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return await self.chat_completion(
            messages=messages,
            provider=provider,
            api_key=api_key,
            json_mode=json_mode,
            temperature=temperature,
            max_tokens=max_tokens,
        )


# ══════════════════════════════════════════════════════════════
# Module-level Singleton
# ══════════════════════════════════════════════════════════════

_client: Optional[UnifiedLLMClient] = None


def get_llm_client() -> UnifiedLLMClient:
    """Get or create the singleton UnifiedLLMClient."""
    global _client
    if _client is None:
        _client = UnifiedLLMClient()
    return _client
