"""
Tests for LLM providers: configuration validation, response parsing,
and error handling — all with mocked HTTP so no real API calls are made.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from app.providers.base import GenerationOptions, ProviderConfigurationError, ProviderResponseError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_http_mock(response_body: dict):
    """Return a mock for http_post_json that yields response_body."""
    m = MagicMock(return_value=response_body)
    return m


# ---------------------------------------------------------------------------
# OpenAI provider
# ---------------------------------------------------------------------------

class TestOpenAIProvider:
    def test_raises_when_no_api_key(self, monkeypatch):
        for var in ("PATCHCLAW_OPENAI_API_KEY", "PATCHCLAW_LLM_API_KEY", "OPENAI_API_KEY"):
            monkeypatch.delenv(var, raising=False)
        from app.providers.openai_provider import OpenAIProvider
        with pytest.raises(ProviderConfigurationError, match="API key"):
            OpenAIProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_parses_response_correctly(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_OPENAI_API_KEY", "test-key")
        response = {"choices": [{"message": {"content": "hello from openai"}}]}
        with patch("app.providers.openai_provider.http_post_json", return_value=response):
            from app.providers.openai_provider import OpenAIProvider
            result = OpenAIProvider().generate_text(system_prompt="s", user_prompt="u")
        assert result == "hello from openai"

    def test_uses_patchclaw_openai_api_key_first(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_OPENAI_API_KEY", "primary-key")
        monkeypatch.setenv("PATCHCLAW_LLM_API_KEY", "fallback-key")
        captured = {}
        def fake_post(url, payload, headers, **kw):
            captured["auth"] = headers.get("Authorization", "")
            return {"choices": [{"message": {"content": "ok"}}]}
        with patch("app.providers.openai_provider.http_post_json", side_effect=fake_post):
            from app.providers.openai_provider import OpenAIProvider
            OpenAIProvider().generate_text(system_prompt="s", user_prompt="u")
        assert "primary-key" in captured["auth"]

    def test_default_model_is_gpt4o_mini(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_OPENAI_API_KEY", "key")
        monkeypatch.delenv("PATCHCLAW_LLM_MODEL", raising=False)
        captured = {}
        def fake_post(url, payload, headers, **kw):
            captured["model"] = payload.get("model")
            return {"choices": [{"message": {"content": "ok"}}]}
        with patch("app.providers.openai_provider.http_post_json", side_effect=fake_post):
            from app.providers.openai_provider import OpenAIProvider
            OpenAIProvider().generate_text(system_prompt="s", user_prompt="u")
        assert captured["model"] == "gpt-4o-mini"

    def test_raises_on_malformed_response(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_OPENAI_API_KEY", "key")
        with patch("app.providers.openai_provider.http_post_json", return_value={"bad": "shape"}):
            from app.providers.openai_provider import OpenAIProvider
            with pytest.raises(ProviderResponseError):
                OpenAIProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_max_output_tokens_included_when_set(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_OPENAI_API_KEY", "key")
        captured = {}
        def fake_post(url, payload, headers, **kw):
            captured["payload"] = payload
            return {"choices": [{"message": {"content": "ok"}}]}
        with patch("app.providers.openai_provider.http_post_json", side_effect=fake_post):
            from app.providers.openai_provider import OpenAIProvider
            OpenAIProvider().generate_text(
                system_prompt="s", user_prompt="u",
                options=GenerationOptions(max_output_tokens=512)
            )
        assert captured["payload"].get("max_completion_tokens") == 512


# ---------------------------------------------------------------------------
# Anthropic provider
# ---------------------------------------------------------------------------

class TestAnthropicProvider:
    def test_raises_when_no_api_key(self, monkeypatch):
        monkeypatch.delenv("PATCHCLAW_ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        from app.providers.anthropic_provider import AnthropicProvider
        with pytest.raises(ProviderConfigurationError, match="API key"):
            AnthropicProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_parses_response_correctly(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_ANTHROPIC_API_KEY", "test-key")
        response = {"content": [{"type": "text", "text": "hello from claude"}]}
        with patch("app.providers.anthropic_provider.http_post_json", return_value=response):
            from app.providers.anthropic_provider import AnthropicProvider
            result = AnthropicProvider().generate_text(system_prompt="s", user_prompt="u")
        assert result == "hello from claude"

    def test_concatenates_multiple_text_blocks(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_ANTHROPIC_API_KEY", "key")
        response = {"content": [
            {"type": "text", "text": "part1"},
            {"type": "tool_use", "id": "x"},   # should be skipped
            {"type": "text", "text": "part2"},
        ]}
        with patch("app.providers.anthropic_provider.http_post_json", return_value=response):
            from app.providers.anthropic_provider import AnthropicProvider
            result = AnthropicProvider().generate_text(system_prompt="s", user_prompt="u")
        assert result == "part1part2"

    def test_raises_on_malformed_response(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_ANTHROPIC_API_KEY", "key")
        with patch("app.providers.anthropic_provider.http_post_json", return_value={"oops": True}):
            from app.providers.anthropic_provider import AnthropicProvider
            with pytest.raises(ProviderResponseError):
                AnthropicProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_sends_correct_headers(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_ANTHROPIC_API_KEY", "my-key")
        captured = {}
        def fake_post(url, payload, headers, **kw):
            captured["headers"] = headers
            return {"content": [{"type": "text", "text": "ok"}]}
        with patch("app.providers.anthropic_provider.http_post_json", side_effect=fake_post):
            from app.providers.anthropic_provider import AnthropicProvider
            AnthropicProvider().generate_text(system_prompt="s", user_prompt="u")
        assert captured["headers"].get("x-api-key") == "my-key"
        assert "anthropic-version" in captured["headers"]


# ---------------------------------------------------------------------------
# Gemini provider
# ---------------------------------------------------------------------------

class TestGeminiProvider:
    def test_raises_when_no_api_key(self, monkeypatch):
        for var in ("PATCHCLAW_GEMINI_API_KEY", "PATCHCLAW_LLM_API_KEY", "GEMINI_API_KEY"):
            monkeypatch.delenv(var, raising=False)
        from app.providers.gemini_provider import GeminiProvider
        with pytest.raises(ProviderConfigurationError, match="API key"):
            GeminiProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_parses_response_correctly(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_GEMINI_API_KEY", "key")
        response = {"candidates": [{"content": {"parts": [{"text": "hello from gemini"}]}}]}
        with patch("app.providers.gemini_provider.http_post_json", return_value=response):
            from app.providers.gemini_provider import GeminiProvider
            result = GeminiProvider().generate_text(system_prompt="s", user_prompt="u")
        assert result == "hello from gemini"

    def test_raises_on_malformed_response(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_GEMINI_API_KEY", "key")
        with patch("app.providers.gemini_provider.http_post_json", return_value={"bad": "shape"}):
            from app.providers.gemini_provider import GeminiProvider
            with pytest.raises(ProviderResponseError):
                GeminiProvider().generate_text(system_prompt="s", user_prompt="u")

    def test_api_key_in_url(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_GEMINI_API_KEY", "gemini-secret")
        captured = {}
        def fake_post(url, payload, headers, **kw):
            captured["url"] = url
            return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
        with patch("app.providers.gemini_provider.http_post_json", side_effect=fake_post):
            from app.providers.gemini_provider import GeminiProvider
            GeminiProvider().generate_text(system_prompt="s", user_prompt="u")
        assert "gemini-secret" in captured["url"]


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

class TestProviderFactory:
    def test_returns_openai_by_default(self, monkeypatch):
        monkeypatch.delenv("PATCHCLAW_LLM_PROVIDER", raising=False)
        from app.providers.factory import get_provider
        from app.providers.openai_provider import OpenAIProvider
        assert isinstance(get_provider(), OpenAIProvider)

    def test_selects_anthropic(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", "anthropic")
        from app.providers.factory import get_provider
        from app.providers.anthropic_provider import AnthropicProvider
        assert isinstance(get_provider(), AnthropicProvider)

    def test_selects_gemini(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", "gemini")
        from app.providers.factory import get_provider
        from app.providers.gemini_provider import GeminiProvider
        assert isinstance(get_provider(), GeminiProvider)

    def test_raises_on_unknown_provider(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", "banana")
        from app.providers.factory import get_provider
        with pytest.raises(ProviderConfigurationError, match="Unsupported"):
            get_provider()

    def test_explicit_name_overrides_env(self, monkeypatch):
        monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", "openai")
        from app.providers.factory import get_provider
        from app.providers.gemini_provider import GeminiProvider
        assert isinstance(get_provider("gemini"), GeminiProvider)
