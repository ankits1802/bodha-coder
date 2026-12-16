from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from app.api import provider_replies
from app.api.bodies import SignatureDraftBody
from app.api.body_limits import SIGNATURE_REQUEST_BYTES
from app.api.request_bodies import CodeRequestBody, CodeVerifyBody, DraftBody, LevelChangeBody, SignBody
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
from app.core.deps import Db, ProviderActor, current_provider
from app.services import provider_devices, provider_links

router = APIRouter(prefix="/respond", tags=["provider"], route_class=ExactRoute)
ProviderSession = Annotated[ProviderActor, Depends(current_provider)]


@router.post("/open", response_model=RespondLink)
async def open_link(body: CodeRequestBody, db: Db, request: Request, device: DeviceCookie = None) -> dict[str, Any]:
    state = await provider_links.open_link(db, body.token, device, client_of(request))
    return {
        "practice_name": state.practice_name,
        "provider_name": state.provider_name,
        "open_requests": state.open_requests,
        "closed": [{"status": item.status, "at": provider_replies.moment(item.at)} for item in state.closed],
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
    return await provider_replies.requests_view(db, store, actor)


@router.get("/requests/{request_id}/document", response_model=DocumentLink)
async def document(request_id: str, db: Db, store: Store, actor: ProviderSession) -> dict[str, str]:
    return {"url": await provider_replies.document_url(db, store, actor, request_id)}


@router.put("/requests/{request_id}/draft", response_model=DraftSaved)
async def save_draft(request_id: str, body: DraftBody, db: Db, actor: ProviderSession) -> dict[str, str | None]:
    return {"preview": await provider_replies.save_draft(db, actor, request_id, body)}


@router.post("/signature/drafts", response_model=SignatureView, max_body_size=SIGNATURE_REQUEST_BYTES)
async def signature_draft(
    body: SignatureDraftBody, db: Db, tools: SigningTools, actor: ProviderSession
) -> dict[str, Any]:
    return await provider_replies.draft_signature(db, tools, actor, body)


@router.post("", response_model=SignedSet)
async def sign(body: SignBody, db: Db, mail: Mail, signer: Sealer, actor: ProviderSession) -> dict[str, Any]:
    return await provider_replies.sign_requests(db, mail, signer, actor, body)


@router.post("/level-change", response_model=LevelChangeResult)
async def answer_level_change(
    body: LevelChangeBody, db: Db, mail: Mail, signer: Sealer, actor: ProviderSession
) -> dict[str, str]:
    return await provider_replies.answer_level(db, mail, signer, actor, body)
