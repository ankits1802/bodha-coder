from __future__ import annotations

from typing import Any

from app.adapters.gemini import GeminiClient
from app.adapters.gemini_generation import CallLimits
from app.ai.contracts import ModelReply
from app.ai.errors import ModelNotConfigured
from app.core.config import Settings

__all__ = ["DEMO_REFUSED", "TextModel", "UnconfiguredTextModel", "build_text_model"]

DEMO_REFUSED = "the demo model cannot turn a request into rules; set GEMINI_BACKEND to developer or vertex"


class UnconfiguredTextModel:
    def __init__(self, reason: str) -> None:
        self._reason = reason

    async def generate(
        self, prompt: str, *, schema: dict[str, Any] | None, pdf: bytes | None = None, system: str | None = None
    ) -> ModelReply:
        raise ModelNotConfigured(self._reason)

    async def aclose(self) -> None:
        return None


TextModel = GeminiClient | UnconfiguredTextModel


def build_text_model(settings: Settings) -> TextModel:
    if settings.gemini_backend == "demo":
        return UnconfiguredTextModel(DEMO_REFUSED)
    try:
        return GeminiClient(settings, limits=CallLimits.for_requests(settings))
    except ModelNotConfigured as error:
        return UnconfiguredTextModel(str(error))
