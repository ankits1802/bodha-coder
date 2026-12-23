from typing import Any, Literal

from app.api.responses.audits import NoteProject
from app.api.responses.base import Channel, NoteStatus, Omittable, RequestStatus, TextSource, View
from app.api.responses.fixes import FixItem, FixListing
from app.api.responses.project_rules import NoteRule
from app.api.responses.review_records import (
    AttestationRecord,
    NoteExportRecord,
    OverrideReason,
    OverrideView,
    RequestPurpose,
    SnapshotRecord,
)
from app.api.responses.rounds import SampleResult
from app.api.responses.sources import NoteSourceView
from app.api.responses.work import BatchRef, NoteSummary
from app.codes.billing_codes import CodeType
from app.codes.fees import RateSetting
from app.models import ANALYSIS_STATUSES, CHOICES, CODE_SET_KINDS, NOTE_CHANGE_FIELDS, RETURN_REASONS, SUGGESTION_KINDS
from app.models.review_rounds import SAMPLED_GROUPS
from app.services.billed_from_note import BilledSource

__all__ = [
    "AddendumAnswer",
    "AddendumQuestion",
    "AddendumRequestView",
    "AnalysisRevision",
    "AnalysisView",
    "AuditOverview",
    "CdiOverview",
    "ClaimEstimate",
    "ClaimEstimates",
    "CmsCdiCompliance",
    "CodeJson",
    "CodeLinkingOpportunity",
    "CodeSetRevision",
    "CodingComplianceCheck",
    "DecisionRecord",
    "EstimateLine",
    "ExamMeasure",
    "Finding",
    "FindingAction",
    "LadderLevel",
    "MipsScope",
    "NoteChangeRecord",
    "NoteDetail",
    "NoteDocumentation",
    "NoteHeader",
    "NoteHistory",
    "NoteText",
    "PointerChoice",
    "ProviderRef",
    "RequiredElement",
    "ReturnReason",
    "ReturnRecord",
    "ReturnView",
    "RosMeasure",
    "SameVisitNote",
    "TextRevision",
    "VisitLadder",
    "VoidInfo",
]

AnalysisStatus = Literal[ANALYSIS_STATUSES]
ReturnReason = Literal[RETURN_REASONS]
Choice = Literal[CHOICES]
FindingAction = Literal["keep", "lower", "raise", "replace", "add", "remove", "review", "ask", "info", "not_applicable"]


class ProviderRef(View):
    id: str
    name: str
    credential: str
    specialty: str | None
    channel: Channel
    reachable: bool


class VoidInfo(View):
    at: str
    by: str | None
    reason: str | None
    was: NoteStatus | None


class ReturnView(View):
    reason: ReturnReason
    note: str | None
    by: str | None
    at: str
    items: int


class NoteHeader(NoteSummary):
    assignee_name: str | None
    billed_source: BilledSource
    patient_age: int | None
    patient_sex: str | None
    provider: ProviderRef
    voided: VoidInfo | None
    returned: ReturnView | None
    project: NoteProject | None
    word_original: bool
    source: NoteSourceView | None


class TextRevision(View):
    revision: int
    source: TextSource
    text: str


class NoteText(TextRevision):
    created_at: str


class CodeLinkingOpportunity(View):
    diagnosis: str
    relatedFindings: str
    suggestion: str


class CdiOverview(View):
    overallCDIScore: int | float | None
    summaryGuidance: str | None
    codeLinkingOpportunities: list[CodeLinkingOpportunity] | None
    refinedAssessmentPlan: str | None


class RequiredElement(View):
    element: str
    present: bool
    location: str | None
    deficiency: str | None


class CodingComplianceCheck(View):
    check: str
    status: Literal["Pass", "Fail", "Warning"]
    finding: str


class CmsCdiCompliance(View):
    standard: str
    compliant: bool
    note: str


class AuditOverview(View):
    overallComplianceScore: int | float | None
    auditSummary: str | None
    requiredElements: list[RequiredElement] | None
    codingCompliance: list[CodingComplianceCheck] | None
    cmsCDICompliance: list[CmsCdiCompliance] | None


class MipsScope(View):
    source: str
    measureIds: list[str]
    omitted: int
    appliedAt: str


class AnalysisView(View):
    id: str
    revision: int
    status: AnalysisStatus
    model: str | None
    prompt_version: str | None
    finished_at: str | None
    failed_sections: list[str]
    cdi: CdiOverview
    audit: AuditOverview
    mips_scope: MipsScope | None
    payer_changed: bool
    outdated: bool
    code_in_note: bool


class Finding(View):
    kind: Literal[SUGGESTION_KINDS]
    key: str
    action: FindingAction
    title: str
    reasoning: str
    code_before: str | None
    code_after: str | None
    evidence: list[str]
    severity: str | None
    detail: dict[str, Any]
    default_choice: Choice
    choice: Choice
    allowed: list[Choice]
    departing_choices: list[Choice]
    override: OverrideView | None
    override_needed: bool
    decided: bool
    decide_again: bool
    amount_change: float | None


class EstimateLine(View):
    code: str
    amount: float | None


class ClaimEstimate(View):
    total: float
    lines: list[EstimateLine]
    unpriced: list[str]


class ClaimEstimates(View):
    release: str
    setting: RateSetting
    billed: ClaimEstimate
    claim: ClaimEstimate
    difference: float


class AnalysisRevision(View):
    revision: int
    reason: str
    status: AnalysisStatus
    model: str | None
    finished_at: str | None
    error: str | None


class CodeJson(View):
    code: str
    type: CodeType
    modifiers: list[str]
    units: Omittable[int] = None
    pointers: Omittable[list[str]] = None


class CodeSetRevision(View):
    kind: Literal[CODE_SET_KINDS]
    revision: int
    codes: list[CodeJson]
    reason: str
    by: str | None
    role: str | None
    at: str
    override_reason: OverrideReason | None
    override_note: str | None


class PointerChoice(View):
    code: str
    diagnoses: list[str]


class DecisionRecord(View):
    key: str
    choice: Choice
    by: str | None
    role: str | None
    at: str
    pointers: PointerChoice | None
    override_reason: OverrideReason | None
    override_note: str | None


class NoteChangeRecord(View):
    field: Literal[NOTE_CHANGE_FIELDS]
    old: str | None
    new: str | None
    reason: str | None
    by: str | None
    at: str


class ReturnRecord(View):
    reason: ReturnReason
    note: str | None
    by: str | None
    role: str | None
    at: str
    flag_reason: str | None


class NoteHistory(View):
    analyses: list[AnalysisRevision]
    code_sets: list[CodeSetRevision]
    decisions: list[DecisionRecord]
    changes: list[NoteChangeRecord]
    snapshots: list[SnapshotRecord]
    exports: list[NoteExportRecord]
    attestations: list[AttestationRecord]
    returns: list[ReturnRecord]


class AddendumQuestion(View):
    key: str
    text: str
    topic: str | None = None
    section: str | None = None
    context: list[str]
    options: list[str]
    detail: Omittable[str] = None
    listing: Omittable[FixListing] = None


class AddendumAnswer(View):
    key: str
    choice: str
    comment: str | None


class AddendumRequestView(View):
    id: str
    status: RequestStatus
    channel: Channel
    questions: list[AddendumQuestion]
    answers: list[AddendumAnswer] | None
    addendum_text: str | None
    hold_claim: bool
    purpose: RequestPurpose
    sent_by: str | None
    asked_by: str | None
    sent_at: str
    answered_at: str | None
    expires_at: str
    extended: bool
    scheduled_at: str | None
    emailed_at: str | None
    reminders: int
    last_reminded_at: str | None
    remind_after: str | None
    opened_at: str | None
    verified_at: str | None
    cancelled_at: str | None


class NoteSample(View):
    round_id: str
    level_group: Literal[SAMPLED_GROUPS]
    result: SampleResult | None


class SameVisitNote(View):
    note_id: str
    file_name: str
    status: NoteStatus
    uploaded_at: str


class LadderLevel(View):
    code: str
    mdm: str | None


class VisitLadder(View):
    family: str
    levels: list[LadderLevel]
    mdm_steps: list[str]


class RosMeasure(View):
    systems: list[str]
    count: int
    minimal: bool
    by_system: bool | None


class ExamMeasure(View):
    systems: list[str]
    count: int
    vitals_only: bool | None
    minimal: bool
    by_system: bool | None


class NoteDocumentation(View):
    ros: RosMeasure | None
    exam: ExamMeasure | None


class NoteDetail(View):
    note: NoteHeader
    batch: BatchRef | None
    failure: str | None
    texts: list[NoteText]
    analysis: AnalysisView | None
    findings: list[Finding]
    visit_ladder: VisitLadder | None
    claim: list[str]
    claim_version: str | None
    estimate: ClaimEstimates | None
    history: NoteHistory
    requests: list[AddendumRequestView]
    sample: NoteSample | None
    same_visits: list[SameVisitNote]
    fixes: list[FixItem]
    documentation: NoteDocumentation | None
    rules: list[NoteRule]
