from typing import Literal

from pydantic import Field

from app.api.responses.base import Lane, NoteStatus, View
from app.services.day_checks import ADMISSION_SAME_DAY, CLONED_TEXT, HIGH_LEVEL_SHARE, TIME_OVER_DAY, VISIT_SAME_DAY

__all__ = [
    "DayDuplicate",
    "DayLevelCount",
    "DayLevelFamily",
    "DayNote",
    "DayProvider",
    "DayRepeatVisit",
    "FlaggedDays",
    "NoteDay",
    "ProviderDay",
]


class DayProvider(View):
    id: str
    name: str


class DayNote(View):
    id: str
    patient_name: str | None
    status: NoteStatus
    lane: Lane | None
    em_code: str | None
    minutes: int | None


class DayLevelCount(View):
    code: str
    count: int


class DayLevelFamily(View):
    family: str
    label: str
    visits: int
    high_level_visits: int
    share: float
    benchmark: float | None
    flagged: bool


class DayDuplicate(View):
    first: str
    second: str
    similarity: float


class DayRepeatVisit(View):
    first: str
    second: str
    rule: Literal[ADMISSION_SAME_DAY, VISIT_SAME_DAY]


class ProviderDay(View):
    provider: DayProvider
    service_date: str
    notes: list[DayNote]
    total_minutes: int
    timed_notes: int
    visits: int
    levels: list[DayLevelCount]
    level_families: list[DayLevelFamily]
    repeat_visits: list[DayRepeatVisit]
    compared: int
    duplicates: list[DayDuplicate]
    flags: list[Literal[TIME_OVER_DAY, CLONED_TEXT, HIGH_LEVEL_SHARE, ADMISSION_SAME_DAY, VISIT_SAME_DAY]]


class NoteDay(ProviderDay):
    note_id: str


class FlaggedDays(View):
    start: str = Field(alias="from")
    end: str = Field(alias="to")
    days: list[ProviderDay]
