from __future__ import annotations

import os

import app.providers.base as provider_base
from app.providers.utils import http_post_json


class GeminiProvider(provider_base.LLMProvider):
    name = "gemini"

    def generate_text(self, *, system_prompt: str, user_prompt: str, options: provider_base.GenerationOptions | None = None) -> str:
        options = options or provider_base.GenerationOptions()
        api_key = (
            os.getenv("PATCHCLAW_GEMINI_API_KEY")
            or os.getenv("PATCHCLAW_LLM_API_KEY")
            or os.getenv("GEMINI_API_KEY")
        )
        if not api_key:
            raise provider_base.ProviderConfigurationError(
                "Missing API key for Gemini provider. "
                "Set PATCHCLAW_GEMINI_API_KEY, PATCHCLAW_LLM_API_KEY, or GEMINI_API_KEY."
            )
        model = os.getenv("PATCHCLAW_LLM_MODEL", "gemini-1.5-flash")
        base_url = os.getenv("PATCHCLAW_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": options.temperature,
            },
        }
        if options.max_output_tokens is not None:
            payload["generationConfig"]["maxOutputTokens"] = options.max_output_tokens
        data = http_post_json(
            f"{base_url}/models/{model}:generateContent?key={api_key}",
            payload,
            headers={},
        )
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(part.get("text", "") for part in parts)
        except Exception as e:
            raise provider_base.ProviderResponseError(f"Unexpected Gemini response shape: {data}") from e
