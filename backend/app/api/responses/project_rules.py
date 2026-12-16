from typing import Literal

from app.api.responses.base import View
from app.codes.project_rules import DRAFT_REASONS, EXAM_SYSTEMS, REQUIRED_ELEMENTS, RULE_KINDS
from app.models.quality import RULE_STATUSES

__all__ = ["ProjectRule", "ProjectRules", "RuleDraft", "RuleParams", "UnmappedPart"]

ExamSystem = Literal[EXAM_SYSTEMS]
RequiredElement = Literal[tuple(REQUIRED_ELEMENTS)]


class RuleParams(View):
    count: int | None = None
    systems: list[ExamSystem] | None = None
    codes: list[str] | None = None
    element: RequiredElement | None = None
    rule_ids: list[str] | None = None


class ProjectRule(View):
    id: str
    kind: Literal[RULE_KINDS]
    params: RuleParams
    source: str
    status: Literal[RULE_STATUSES]
    hits: int
    unchecked: int
    part_of: list[str]
    practice_rule_id: str | None


class ProjectRules(View):
    rules: list[ProjectRule]
    approved: int
    proposed: int
    pending: bool


class UnmappedPart(View):
    text: str
    reason: Literal[DRAFT_REASONS]


class RuleDraft(View):
    rules: list[ProjectRule]
    unmapped: list[UnmappedPart]
