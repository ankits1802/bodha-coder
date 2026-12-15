from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from google.genai import types

from app.core.config import Settings

__all__ = ["CallLimits", "Generation", "generation_config"]


@dataclass(frozen=True)
class CallLimits:
    timeout_seconds: float
    thinking_budget: int

    @classmethod
    def for_requests(cls, settings: Settings) -> CallLimits:
        return cls(float(settings.text_model_timeout_seconds), settings.text_model_thinking_budget)


@dataclass(frozen=True)
class Generation:
    temperature: float
    seed: int
    thinking_budget: int | None
    max_output_tokens: int

    @classmethod
    def of(cls, settings: Settings) -> Generation:
        return cls(
            settings.gemini_temperature,
            settings.gemini_seed,
            settings.gemini_thinking_budget,
            settings.gemini_max_output_tokens,
        )


def generation_config(
    system: str | None,
    generation: Generation,
    *,
    mime_type: str | None = None,
    schema: dict[str, Any] | None = None,
) -> types.GenerateContentConfig:
    thinking = generation.thinking_budget
    return types.GenerateContentConfig(
        temperature=generation.temperature,
        seed=generation.seed,
        max_output_tokens=generation.max_output_tokens,
        thinking_config=types.ThinkingConfig(thinking_budget=thinking) if thinking is not None else None,
        system_instruction=system,
        response_mime_type=mime_type,
        response_schema=copy.deepcopy(schema) if schema is not None else None,
    )
