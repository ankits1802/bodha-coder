from typing import Literal

from app.api.responses.base import RequestStatus, View
from app.api.responses.fixes import FixListing
from app.api.responses.notes import AddendumAnswer, AddendumQuestion, TextRevision
from app.api.responses.review_records import RequestPurpose
from app.api.responses.signatures import SignatureView
from app.services.fix_items import FIX_ORDER
from app.services.provider_missing import MISSING_KINDS

__all__ = [
    "ClosedRequest",
    "CodeSent",
    "DraftSaved",
    "DraftView",
    "FixSection",
    "LevelChangeView",
    "MissingKind",
    "MissingKindName",
    "MyNoteRow",
    "MyNotes",
    "ProviderFix",
    "ProviderLevelRow",
    "ProviderRequest",
    "ProviderRequests",
    "ProviderToken",
    "RequestPatient",
    "RespondLink",
    "SignedAddendum",
    "SignedSet",
]


class CodeSent(View):
    sent_to: str


class ProviderToken(View):
    provider_token: str


class ClosedRequest(View):
    status: Literal["answered", "cancelled", "expired"]
    at: str | None


class RespondLink(View):
    practice_name: str
    provider_name: str
    open_requests: int
    closed: list[ClosedRequest]
    can_verify: bool
    provider_token: str | None


class RequestPatient(View):
    name: str | None
    age: int | None
    sex: str | None


class LevelChangeView(View):
    billed: str | None
    approved: str | None
    shown: str
    direction: Literal["lower", "raise"]
    answers: list[Literal["accept", "addendum", "approve", "keep"]]
    steps: list[str]


MissingKindName = Literal[MISSING_KINDS]


class MissingKind(View):
    kind: MissingKindName
    count: int
    elements: list[Literal["problems", "data", "risk"]]


FixSection = Literal[FIX_ORDER]


class ProviderFix(View):
    kind: MissingKindName
    text: str | None
    element: Literal["problems", "data", "risk"] | None
    section: FixSection
    detail: str | None = None
    listing: FixListing | None = None


class DraftView(View):
    answers: list[AddendumAnswer]
    wording: str | None


class ProviderLevelRow(View):
    element: Literal["problems", "data", "risk", "time"]
    needed: str | int | None
    shown: str | int | None
    met: bool | None
    quotes: list[str]


class ProviderRequest(View):
    id: str
    status: RequestStatus
    purpose: RequestPurpose
    patient: RequestPatient
    service_date: str
    visit_type: str
    place_code: str
    place_name: str | None
    requested_by: str | None
    requested_at: str
    answered_at: str | None
    expires_at: str
    questions: list[AddendumQuestion]
    texts: list[TextRevision]
    addendum_text: str | None
    attestation: str
    level_change: LevelChangeView | None
    level_rows: list[ProviderLevelRow] | None
    missing: list[MissingKind]
    fixes: list[ProviderFix]
    draft: DraftView | None
    preview: str | None


class ProviderRequests(View):
    practice_name: str
    provider_name: str
    signature: SignatureView | None
    requests: list[ProviderRequest]


class MyNoteRow(View):
    request_id: str
    note_id: str
    purpose: RequestPurpose
    patient: RequestPatient
    service_date: str
    visit_type: str
    place_name: str | None
    questions: int
    expires_at: str
    answered_at: str | None


class MyNotes(View):
    practice_name: str
    provider_name: str
    needs_you: list[MyNoteRow]
    waiting: list[MyNoteRow]
    done_this_month: int


class DraftSaved(View):
    preview: str | None


class SignedAddendum(View):
    request_id: str
    addendum_text: str


class SignedSet(View):
    signed: list[SignedAddendum]
