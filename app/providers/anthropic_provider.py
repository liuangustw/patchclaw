from __future__ import annotations

import os

import app.providers.base as provider_base
from app.providers.utils import http_post_json


class AnthropicProvider(provider_base.LLMProvider):
    name = "anthropic"

    def generate_text(self, *, system_prompt: str, user_prompt: str, options: provider_base.GenerationOptions | None = None) -> str:
        options = options or provider_base.GenerationOptions()
        api_key = os.getenv("PATCHCLAW_ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise provider_base.ProviderConfigurationError(
                "Missing API key for Anthropic provider. Set PATCHCLAW_ANTHROPIC_API_KEY or ANTHROPIC_API_KEY."
            )
        base_url = os.getenv("PATCHCLAW_ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
        model = os.getenv("PATCHCLAW_LLM_MODEL", "claude-3-5-haiku-latest")
        payload = {
            "model": model,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "temperature": options.temperature,
            "max_tokens": options.max_output_tokens or 4096,
        }
        data = http_post_json(
            f"{base_url}/messages",
            payload,
            headers={
                "x-api-key": api_key,
                "anthropic-version": os.getenv("PATCHCLAW_ANTHROPIC_VERSION", "2023-06-01"),
            },
        )
        try:
            blocks = data["content"]
            return "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        except Exception as e:
            raise provider_base.ProviderResponseError(f"Unexpected Anthropic response shape: {data}") from e
