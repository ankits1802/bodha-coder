from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from app.api.bodies import SignatureDraftBody
from app.api.request_bodies import (
    CodeRequestBody,
    CodeVerifyBody,
    DraftBody,
    LevelChangeBody,
    ProviderSigningBody,
    SignBody,
)
from app.api.responses.base import DocumentLink, ExactRoute
from app.api.responses.respond import CodeSent, DraftSaved, ProviderRequests, ProviderToken, RespondLink, SignedSet
from app.api.responses.review_records import LevelChangeResult
from app.api.responses.signatures import SignatureView
from app.api.wiring import (
    DeviceCookie,
    Mail,
    Sealer,
    SigningTools,
    Store,
    clear_device_cookie,
    client_of,
    set_device_cookie,
)
from app.core.config import get_settings
from app.core.deps import Db, ProviderActor, current_provider
from app.services import (
    level_changes,
    provider_devices,
    provider_links,
    provider_session,
    provider_signing,
    request_updates,
    signatures,
)
from app.services.addenda import shown_questions
from app.services.addendum_text import Answer
from app.services.attestations import attestation_for

router = APIRouter(prefix="/respond", tags=["provider"], route_class=ExactRoute)
ProviderSession = Annotated[ProviderActor, Depends(current_provider)]


def _owner(actor: ProviderActor) -> signatures.SignatureOwner:
    return signatures.SignatureOwner.provider(actor.provider_id, actor.practice_id)


def _choice(body: ProviderSigningBody) -> signatures.SignatureChoice:
    return signatures.SignatureChoice(body.signature_id, body.remember_signature)


def _moment(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


@router.post("/open", response_model=RespondLink)
async def open_link(body: CodeRequestBody, db: Db, request: Request, device: DeviceCookie = None) -> dict[str, Any]:
    state = await provider_links.open_link(db, body.token, device, client_of(request))
    return {
        "practice_name": state.practice_name,
        "provider_name": state.provider_name,
        "open_requests": state.open_requests,
        "closed": [{"status": item.status, "at": _moment(item.at)} for item in state.closed],
        "can_verify": state.can_verify,
        "provider_token": state.provider_token,
    }


@router.post("/code", response_model=CodeSent)
async def send_code(body: CodeRequestBody, db: Db, mail: Mail) -> dict[str, str]:
    return {"sent_to": await provider_links.send_code(db, mail, body.token)}


@router.post("/verify", response_model=ProviderToken)
async def verify(body: CodeVerifyBody, db: Db, request: Request, response: Response) -> dict[str, str]:
    client = client_of(request)
    verified = await provider_links.verify_code(db, body.token, body.code, client, remember=body.remember_device)
    if verified.device_token:
        set_device_cookie(response, verified.device_token)
    return {"provider_token": verified.provider_token}


@router.post("/renew", response_model=ProviderToken)
async def renew(actor: ProviderSession) -> dict[str, str]:
    return {"provider_token": provider_links.issue_provider_token(actor)}


@router.post("/device/forget", status_code=204)
async def forget_device(db: Db, actor: ProviderSession, response: Response, device: DeviceCookie = None) -> None:
    await provider_devices.forget_device(db, actor, device)
    clear_device_cookie(response)


@router.get("", response_model=ProviderRequests)
async def requests(db: Db, store: Store, actor: ProviderSession) -> dict[str, Any]:
    provider, practice, cards = await provider_session.provider_requests(db, actor)
    remembered = await signatures.adopted_signature(db, _owner(actor))
    return {
        "practice_name": practice.name,
        "provider_name": provider_session.signer_label(provider),
        "signature": await signatures.signature_card(store, remembered) if remembered else None,
        "requests": [await _card_view(db, card) for card in cards],
    }


async def _card_view(db: Db, card: provider_session.RequestCard) -> dict[str, Any]:
    request, note = card.request, card.note
    return {
        "id": request.id,
        "status": request.status,
        "purpose": request.purpose,
        "patient": {"name": note.patient_name, "age": note.patient_age, "sex": note.patient_sex},
        "service_date": note.service_date.isoformat(),
        "visit_type": note.visit_type,
        "place_code": note.place_code,
        "place_name": card.place_name,
        "requested_by": card.requested_by,
        "requested_at": request.created_at.isoformat(),
        "answered_at": _moment(request.answered_at),
        "expires_at": request.expires_at.isoformat(),
        "questions": shown_questions(request.questions),
        "texts": [{"revision": t.revision, "source": t.source, "text": t.text} for t in card.texts],
        "addendum_text": request.addendum_text,
        "attestation": attestation_for(request.purpose),
        "level_change": await level_changes.level_view(db, request),
        "draft": {"answers": card.draft.answers, "wording": card.draft.wording} if card.draft else None,
        "preview": card.preview,
    }


@router.get("/requests/{request_id}/document", response_model=DocumentLink)
async def document(request_id: str, db: Db, store: Store, actor: ProviderSession) -> dict[str, str]:
    key = await provider_session.provider_document_key(db, actor, request_id)
    return {"url": await store.signed_url(key, seconds=get_settings().pdf_link_seconds)}


@router.put("/requests/{request_id}/draft", response_model=DraftSaved)
async def save_draft(request_id: str, body: DraftBody, db: Db, actor: ProviderSession) -> dict[str, str | None]:
    answers = [Answer(item.key, item.choice, item.comment) for item in body.answers]
    return {"preview": await provider_session.save_draft(db, actor, request_id, answers, body.wording)}


@router.post("/signature/drafts", response_model=SignatureView)
async def signature_draft(
    body: SignatureDraftBody, db: Db, tools: SigningTools, actor: ProviderSession
) -> dict[str, Any]:
    draft = signatures.SignatureDraft(body.source, body.typed_name, body.image, actor.ip, actor.user_agent)
    row = await signatures.capture(db, tools, _owner(actor), draft)
    return await signatures.signature_card(tools.store, row)


@router.post("", response_model=SignedSet)
async def sign(body: SignBody, db: Db, mail: Mail, signer: Sealer, actor: ProviderSession) -> dict[str, Any]:
    items = [
        provider_signing.SignedItem(
            item.request_id, [Answer(a.key, a.choice, a.comment) for a in item.answers], item.wording
        )
        for item in body.items
    ]
    reply = provider_signing.SignedSet(items, body.confirmed, body.attestation, _choice(body))
    outcome = await provider_signing.sign_set(db, signer, actor, reply)
    await request_updates.tell_senders(db, mail, outcome.signed, request_updates.ANSWERED_UPDATE)
    return {"signed": [{"request_id": item.id, "addendum_text": item.addendum_text or ""} for item in outcome.requests]}


@router.post("/level-change", response_model=LevelChangeResult)
async def answer_level_change(
    body: LevelChangeBody, db: Db, mail: Mail, signer: Sealer, actor: ProviderSession
) -> dict[str, str]:
    reply = level_changes.LevelAnswer(
        body.request_id, body.answer, body.comment, body.confirmed, body.attestation, _choice(body)
    )
    request = await level_changes.answer_level_change(db, mail, signer, actor, reply)
    return {"status": request.status, "answer": body.answer}
