from __future__ import annotations

from app.adapters.demo_file_fields import DemoFileReader
from app.adapters.gemini import GeminiClient
from app.adapters.gemini_generation import CallLimits
from app.adapters.text_models import UnconfiguredTextModel
from app.ai.errors import ModelNotConfigured
from app.core.config import DEMO_MODEL, Settings

__all__ = ["FileReaderModel", "build_file_reader", "file_reader_model"]

FileReaderModel = GeminiClient | DemoFileReader | UnconfiguredTextModel


def file_reader_model(settings: Settings) -> str:
    return DEMO_MODEL if settings.gemini_backend == "demo" else settings.file_read_model


def build_file_reader(settings: Settings) -> FileReaderModel:
    if settings.gemini_backend == "demo":
        return DemoFileReader()
    limits = CallLimits(float(settings.file_read_timeout_seconds), settings.file_read_thinking_budget)
    try:
        return GeminiClient(settings.model_copy(update={"gemini_model": settings.file_read_model}), limits=limits)
    except ModelNotConfigured as error:
        return UnconfiguredTextModel(str(error))
