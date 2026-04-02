from __future__ import annotations

import os

import app.providers.base as provider_base
from app.providers.utils import http_post_json


class OpenAIProvider(provider_base.LLMProvider):
    name = "openai"

    def generate_text(self, *, system_prompt: str, user_prompt: str, options: provider_base.GenerationOptions | None = None) -> str:
        options = options or provider_base.GenerationOptions()
        api_key = os.getenv("PATCHCLAW_OPENAI_API_KEY") or os.getenv("PATCHCLAW_LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise provider_base.ProviderConfigurationError(
                "Missing API key for OpenAI provider. "
                "Set PATCHCLAW_OPENAI_API_KEY, PATCHCLAW_LLM_API_KEY, or OPENAI_API_KEY."
            )
        base_url = os.getenv("PATCHCLAW_OPENAI_BASE_URL") or os.getenv("PATCHCLAW_LLM_BASE_URL", "https://api.openai.com/v1")
        base_url = base_url.rstrip("/")
        model = os.getenv("PATCHCLAW_LLM_MODEL", "gpt-4o-mini")
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": options.temperature,
        }
        if options.max_output_tokens is not None:
            payload["max_completion_tokens"] = options.max_output_tokens
        data = http_post_json(
            f"{base_url}/chat/completions",
            payload,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        try:
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            raise provider_base.ProviderResponseError(f"Unexpected OpenAI response shape: {data}") from e
