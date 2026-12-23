from typing import Literal

from app.api.responses.base import View
from app.api.responses.project_rules import RuleParams, UnmappedPart
from app.codes.project_rules import DRAFTED_KINDS
from app.services.specialty_rules import EDITED, PRACTICE_WIDE, PRESET

__all__ = ["SpecialtyDraft", "SpecialtyListView", "SpecialtySummary"]


class SpecialtySummary(View):
    key: str
    name: str
    covers: str
    edited: bool
    providers: int


class ListedProvider(View):
    id: str
    name: str


class ListedCode(View):
    code: str
    label: str | None


class ListedRule(View):
    id: str
    kind: Literal[DRAFTED_KINDS]
    params: RuleParams
    needs: str
    source: str
    url: str | None


class SpecialtyListView(View):
    key: str
    name: str
    state: Literal[PRESET, EDITED, PRACTICE_WIDE]
    revision: int
    provider_id: str | None
    providers: list[ListedProvider]
    codes: list[ListedCode]
    rules: list[ListedRule]


class DraftedListRule(View):
    kind: Literal[DRAFTED_KINDS]
    params: RuleParams
    source: str


class SpecialtyDraft(View):
    rules: list[DraftedListRule]
    unmapped: list[UnmappedPart]
