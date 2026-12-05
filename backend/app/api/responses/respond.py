from typing import Literal

from app.api.responses.base import RequestStatus, View
from app.api.responses.notes import AddendumAnswer, AddendumQuestion, TextRevision
from app.api.responses.review_records import RequestPurpose
from app.api.responses.signatures import SignatureView

__all__ = [
    "ClosedRequest",
    "CodeSent",
    "DraftSaved",
    "DraftView",
    "LevelChangeView",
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


class DraftView(View):
    answers: list[AddendumAnswer]
    wording: str | None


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
    draft: DraftView | None
    preview: str | None


class ProviderRequests(View):
    practice_name: str
    provider_name: str
    signature: SignatureView | None
    requests: list[ProviderRequest]


class DraftSaved(View):
    preview: str | None


class SignedAddendum(View):
    request_id: str
    addendum_text: str


class SignedSet(View):
    signed: list[SignedAddendum]
