from __future__ import annotations

import os

from app.providers.anthropic_provider import AnthropicProvider
import app.providers.base as provider_base
from app.providers.gemini_provider import GeminiProvider
from app.providers.openai_provider import OpenAIProvider


def _normalize_provider_name(raw_name: str | None) -> provider_base.LLMProviderName:
    normalized = (raw_name or os.getenv("PATCHCLAW_LLM_PROVIDER") or provider_base.LLMProviderName.OPENAI.value).strip().lower()
    if not normalized:
        normalized = provider_base.LLMProviderName.OPENAI.value
    try:
        return provider_base.LLMProviderName(normalized)
    except ValueError as e:
        raise provider_base.ProviderConfigurationError(f"Unsupported provider: {normalized}") from e


def get_provider(provider_name: str | None = None) -> provider_base.LLMProvider:
    name = _normalize_provider_name(provider_name)
    if name is provider_base.LLMProviderName.OPENAI:
        return OpenAIProvider()
    if name is provider_base.LLMProviderName.GEMINI:
        return GeminiProvider()
    if name is provider_base.LLMProviderName.ANTHROPIC:
        return AnthropicProvider()
    raise provider_base.ProviderConfigurationError(f"Unsupported provider: {name.value}")
