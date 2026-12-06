from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Practice
from app.services.passage_index import PASSAGE_RETENTION_DAYS
from app.services.repeat_visit_settings import RepeatSettings, longest_days, repeat_settings, settings_view

__all__ = ["BASE_WINDOW_DAYS", "copied_text_days", "practice_window_days", "repeat_visits_view"]

BASE_WINDOW_DAYS = 60


def copied_text_days(settings: RepeatSettings) -> int:
    longest = longest_days(settings.windows) if settings.windows else BASE_WINDOW_DAYS
    return min(max(BASE_WINDOW_DAYS, longest), PASSAGE_RETENTION_DAYS)


async def practice_window_days(db: AsyncSession, practice_id: str) -> int:
    return copied_text_days(repeat_settings(await db.get_one(Practice, practice_id)))


def repeat_visits_view(settings: RepeatSettings) -> dict[str, Any]:
    return {**settings_view(settings), "copied_text_days": copied_text_days(settings)}
