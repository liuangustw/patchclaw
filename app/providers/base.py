from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class ProviderError(RuntimeError):
    pass



class LLMProviderName(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"


class ProviderConfigurationError(ProviderError):
    pass


class ProviderResponseError(ProviderError):
    pass


@dataclass
class GenerationOptions:
    temperature: float = 0.1
    max_output_tokens: int | None = None


class LLMProvider(Protocol):
    name: str

    def generate_text(self, *, system_prompt: str, user_prompt: str, options: GenerationOptions | None = None) -> str:
        ...
