from typing import Literal

from app.api.responses.base import NoteStatus, View
from app.models.quality import AUDIT_PROJECT_STATUSES
from app.models.review_rounds import LEVEL_GROUPS
from app.services.audit_notes import LEVEL_ELEMENTS

__all__ = [
    "AuditFigures",
    "AuditNote",
    "AuditNotePage",
    "AuditProject",
    "AuditProjectDetail",
    "AuditProjects",
    "AuditTotals",
    "CoderImport",
    "CodeShare",
    "MonthShare",
    "NoteVisit",
    "PatientSeenOften",
    "ProjectFlags",
    "ProjectShare",
    "ProviderShare",
    "ReadFailure",
    "ShareStanding",
    "VisitLevelShares",
    "VisitWhy",
    "WhyLevel",
]

ProjectStatus = Literal[AUDIT_PROJECT_STATUSES]
ProjectState = Literal["empty", "reading", "incomplete", "ready", "closed"]
ShareStanding = Literal["few", "in_range", "above", "far_above"]
LevelGroup = Literal[LEVEL_GROUPS]
LevelElement = Literal[LEVEL_ELEMENTS]


class AuditFigures(View):
    total: int
    read: int
    failed: int
    unread: int
    level_correct: int
    billed_higher: int
    billed_lower: int
    revert: float
    unpriced: int
    compared: int
    agreed: int


class AuditProject(View):
    id: str
    name: str
    provider_id: str
    provider_name: str
    starts_on: str
    ends_on: str
    billed_codes: list[str] | None
    status: ProjectStatus
    state: ProjectState
    created_at: str
    figures: AuditFigures


class AuditTotals(View):
    projects: int
    read: int
    billed_higher: int
    revert: float


class AuditProjects(View):
    projects: list[AuditProject]
    totals: AuditTotals


class NoteVisit(View):
    id: str
    service_date: str


class PatientSeenOften(View):
    provider_id: str
    provider_name: str
    month: str
    patient_name: str
    visits: int
    notes: list[NoteVisit]


class CodeShare(View):
    visits: int
    coded: int
    share: float | None


class MonthShare(CodeShare):
    month: str


class ProjectShare(View):
    code: str
    project: CodeShare
    practice: CodeShare
    standing: ShareStanding
    months: list[MonthShare]


class ProjectFlags(View):
    threshold: int
    seen_often: list[PatientSeenOften]
    share: ProjectShare | None


class ReadFailure(View):
    reason: str
    notes: int


class AuditProjectDetail(AuditProject):
    minutes_left: int | None
    codes: list[str]
    failures: list[ReadFailure]
    flags: ProjectFlags


class WhyLevel(View):
    element: LevelElement
    needed: str | int | None
    shown: str | int | None
    met: bool | None


class VisitWhy(View):
    reasoning: str
    mdm_level: str | None
    basis: str | None
    time_minutes: int | None
    levels: list[WhyLevel]


class AuditNote(View):
    id: str
    service_date: str
    patient_name: str | None
    file_name: str
    status: NoteStatus
    level_group: LevelGroup | None
    billed: str | None
    bodha: str | None
    coder: str | None
    difference: float | None
    why: VisitWhy | None


class AuditNotePage(View):
    items: list[AuditNote]
    total: int
    offset: int
    page_size: int


class CoderImport(View):
    rows: int
    matched: int
    unmatched: int
    invalid: int


class ProviderShare(CodeShare):
    provider_id: str
    provider_name: str
    standing: ShareStanding
    months: list[MonthShare]


class VisitLevelShares(View):
    period: Literal["month", "quarter"]
    value: str
    code: str
    threshold: int
    practice: CodeShare
    providers: list[ProviderShare]
    seen_often: list[PatientSeenOften]
