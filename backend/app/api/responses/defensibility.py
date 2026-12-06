from typing import Literal

from pydantic import Field

from app.api.responses.base import Lane, NoteStatus, View
from app.api.responses.work import LaneReason
from app.models import SECTIONS
from app.services.day_checks import ADMISSION_SAME_DAY, CLONED_TEXT, HIGH_LEVEL_SHARE, TIME_OVER_DAY, VISIT_SAME_DAY

__all__ = [
    "CopiedPattern",
    "CopiedPatternDetail",
    "CopiedTemplate",
    "CopiedTextMonth",
    "CopiedTextNote",
    "CopiedTextProvider",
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

PassageSection = Literal[SECTIONS]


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


class CopiedPattern(View):
    cluster_id: int
    section: PassageSection
    notes: int
    patients: int
    first_date: str
    last_date: str


class CopiedTextNote(View):
    id: str
    patient_name: str | None
    file_name: str
    service_date: str
    status: NoteStatus
    lane: Lane | None
    lane_reason: LaneReason | None
    headline: str | None


class CopiedTextProvider(View):
    provider_id: str
    provider_name: str
    notes: int
    patterns: list[CopiedPattern]
    outside_ai_notes: list[CopiedTextNote]


class CopiedTextMonth(View):
    month: str
    window_days: int
    providers: list[CopiedTextProvider]


class CopiedPatternDetail(View):
    cluster_id: int
    section: PassageSection
    passage: str
    source_note_id: str
    approved: bool
    notes: list[CopiedTextNote]


class CopiedTemplate(View):
    cluster_id: int
    approved_at: str
    approved_by_name: str
