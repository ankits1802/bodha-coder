from typing import Literal

from app.api.responses.base import NoteStatus, View
from app.api.responses.rounds import SampledGroup
from app.api.responses.work import GroupCounts, LaneCounts, ProjectRef, VisitFolder
from app.models.quality import AUDIT_PROJECT_STATUSES, AUDIT_VERDICT_REASONS
from app.models.review_rounds import LEVEL_GROUPS, ROUND_STATUSES
from app.services.audit_notes import CHECKLIST_MARKS, LEVEL_ELEMENTS, MISSING_MODIFIER
from app.services.level_card import ABSENT, NOT_REQUIRED, PRESENT

__all__ = [
    "AuditFigures",
    "AuditNote",
    "AuditNotePage",
    "AuditProject",
    "AuditProjectDetail",
    "AuditProjectReview",
    "AuditProjects",
    "AuditTotals",
    "AuditVerdictView",
    "ChecklistLine",
    "CoderImport",
    "CodeShare",
    "MonthShare",
    "NoteProject",
    "NoteVisit",
    "PatientSeenOften",
    "ProjectFlags",
    "ProjectFolder",
    "ProjectFolders",
    "ProjectShare",
    "ProviderShare",
    "ReadFailure",
    "RoundSummary",
    "ShareStanding",
    "VisitLevelShares",
    "VisitWhy",
    "WhyLevel",
]

ProjectStatus = Literal[AUDIT_PROJECT_STATUSES]
ProjectState = Literal["empty", "reading", "incomplete", "ready", "closed"]
ShareStanding = Literal["few", "in_range", "above", "far_above", "no_baseline"]
LevelGroup = Literal[LEVEL_GROUPS]
LevelElement = Literal[LEVEL_ELEMENTS]
NoteOutcome = Literal[(*LEVEL_GROUPS, MISSING_MODIFIER)]
RequiredComponent = Literal[PRESENT, ABSENT, NOT_REQUIRED]
ChecklistMark = Literal[CHECKLIST_MARKS]


class AuditFigures(View):
    total: int
    read: int
    failed: int
    unread: int
    audited: int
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
    patients: int
    share: ProjectShare | None


class ReadFailure(View):
    reason: str
    notes: int


class AuditProjectDetail(AuditProject):
    minutes_left: int | None
    codes: list[str]
    failures: list[ReadFailure]
    outside_codes: int
    flags: ProjectFlags


class WhyLevel(View):
    element: LevelElement
    needed: str | int | None
    shown: str | int | None
    met: bool | None
    component: RequiredComponent | None


class ChecklistLine(View):
    table: str
    item: str
    mark: ChecklistMark


class VisitWhy(View):
    reasoning: str
    mdm_level: str | None
    basis: str | None
    time_minutes: int | None
    levels: list[WhyLevel]
    recommendation: str | None
    checklist: list[ChecklistLine]


class AuditNote(View):
    id: str
    service_date: str
    patient_name: str | None
    file_name: str
    status: NoteStatus
    level_group: LevelGroup | None
    outcome: NoteOutcome | None
    billed: str | None
    bodha: str | None
    audited: bool
    audited_level: str | None
    coder: str | None
    difference: float | None
    why: VisitWhy | None


class AuditNotePage(View):
    items: list[AuditNote]
    total: int
    offset: int
    page_size: int


class ProjectFolder(VisitFolder):
    total: int
    billed_higher: int
    billed_lower: int
    level_correct: int


class ProjectFolders(View):
    folders: list[ProjectFolder]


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


class RoundSummary(View):
    level_group: SampledGroup
    percent: int
    waiting: int
    status: Literal[ROUND_STATUSES] | None
    notes: int
    samples: int
    checked: int


class AuditProjectReview(View):
    id: str
    name: str
    provider_name: str
    starts_on: str
    ends_on: str
    billed_codes: list[str] | None
    status: ProjectStatus
    lanes: LaneCounts
    groups: GroupCounts
    failed: int
    audited: int
    rounds: list[RoundSummary]


class AuditVerdictView(View):
    code: str | None
    codes: list[str]
    reason: Literal[AUDIT_VERDICT_REASONS]
    by: str
    at: str


class NoteProject(ProjectRef):
    verdict: AuditVerdictView | None
