from __future__ import annotations

import asyncio
from typing import Any

from app.adapters.demo_model import DemoImageModel
from app.adapters.gemini import GeminiClient
from app.ai.contracts import ModelReply
from app.ai.errors import ModelNotConfigured, ModelUnavailable
from app.ai.signature_check import ImageModel
from app.core.config import IN_REQUEST_MODEL_SECONDS, Settings

__all__ = ["BoundedImageModel", "UnconfiguredImageModel", "build_image_model"]

IN_REQUEST_RETRIES = 0


class UnconfiguredImageModel:
    def __init__(self, reason: str) -> None:
        self._reason = reason

    async def inspect_image(self, prompt: str, *, schema: dict[str, Any], image: bytes, mime_type: str) -> ModelReply:
        raise ModelNotConfigured(self._reason)

    async def aclose(self) -> None:
        return None


class BoundedImageModel:
    def __init__(self, model: ImageModel, *, seconds: float) -> None:
        self._model = model
        self._seconds = seconds

    async def inspect_image(self, prompt: str, *, schema: dict[str, Any], image: bytes, mime_type: str) -> ModelReply:
        try:
            async with asyncio.timeout(self._seconds):
                return await self._model.inspect_image(prompt, schema=schema, image=image, mime_type=mime_type)
        except TimeoutError as error:
            raise ModelUnavailable(f"The image check took longer than {self._seconds:g} s.") from error

    async def aclose(self) -> None:
        await self._model.aclose()


def build_image_model(settings: Settings) -> ImageModel:
    if settings.gemini_backend == "demo":
        return DemoImageModel()
    try:
        model = GeminiClient(settings, max_retries=IN_REQUEST_RETRIES)
    except ModelNotConfigured as error:
        return UnconfiguredImageModel(str(error))
    return BoundedImageModel(model, seconds=IN_REQUEST_MODEL_SECONDS)
