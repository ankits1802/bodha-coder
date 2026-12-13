from typing import Literal

from app.api.responses.base import View
from app.models.review_rounds import ROUND_STATUSES, SAMPLE_RESULTS, SAMPLED_GROUPS

__all__ = ["GroupRound", "RoundApproved", "RoundDetail", "RoundSample", "SampleResult", "SampledGroup"]

SampledGroup = Literal[SAMPLED_GROUPS]
SampleResult = Literal[SAMPLE_RESULTS]


class RoundSample(View):
    note_id: str
    patient_name: str | None
    provider_name: str
    service_date: str
    assigned_to: str | None
    result: SampleResult | None


class RoundDetail(View):
    id: str
    status: Literal[ROUND_STATUSES]
    widened: bool
    notes: int
    next_page: int
    samples: list[RoundSample]


class GroupRound(View):
    level_group: SampledGroup
    project_id: str | None
    percent: int
    waiting: int
    round: RoundDetail | None
    ended: bool


class RoundApproved(View):
    approved: list[str]
    skipped: list[str]
    more: bool
