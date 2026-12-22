from typing import Literal

from pydantic import Field

from app.api.responses.base import View
from app.services.expenditure import SPEND_TIME_ZONE
from app.services.plans import PLAN_KEYS

__all__ = [
    "CostlyNote",
    "CostlyNotes",
    "Expenditure",
    "FileReadSpend",
    "PracticeSpend",
    "ProviderSpend",
    "SpendFigures",
    "WorkSpend",
]


class SpendFigures(View):
    analyses: int
    notes: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    cost_per_note_usd: float | None
    unpriced_analyses: int


class ProviderSpend(SpendFigures):
    id: str
    name: str


class WorkSpend(SpendFigures):
    project_id: str | None
    project_name: str | None


class PracticeSpend(SpendFigures):
    id: str
    name: str
    plan: Literal[PLAN_KEYS]
    chart_rate_cents: int | None
    providers: list[ProviderSpend]
    work: list[WorkSpend]


class FileReadSpend(View):
    reads: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced_reads: int


class CallSpend(View):
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced_calls: int


class OtherCallSpend(View):
    rule_drafts: CallSpend
    evaluations: CallSpend
    file_splits: CallSpend


class CostlyNote(View):
    note_id: str
    practice_id: str
    practice_name: str
    provider_name: str
    reads: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    last_read_at: str | None


class CostlyNotes(View):
    threshold_usd: float
    total: int
    items: list[CostlyNote]


class Expenditure(View):
    start: str = Field(alias="from")
    end: str = Field(alias="to")
    time_zone: Literal[SPEND_TIME_ZONE]
    totals: SpendFigures
    practices: list[PracticeSpend]
    unpriced_models: list[str]
    file_reads: FileReadSpend
    other_calls: OtherCallSpend
    costly: CostlyNotes
