from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.api import provider_replies
from app.api.bodies import SignatureDraftBody
from app.api.body_limits import SIGNATURE_REQUEST_BYTES
from app.api.request_bodies import DraftBody, LevelChangeBody, SignBody
from app.api.responses.base import DocumentLink, ExactRoute, file_download, inline_file
from app.api.responses.document_words import DocumentWords
from app.api.responses.respond import DraftSaved, MyNotes, ProviderRequests, SignedSet
from app.api.responses.review_records import LevelChangeResult
from app.api.responses.signatures import SignatureView
from app.api.wiring import Mail, Sealer, SigningTools, Store
from app.core.deps import Db, ProviderActor, provider_account, signing_provider_account
from app.services import provider_home
from app.services.note_files import PDF_TYPE

router = APIRouter(prefix="/my-notes", tags=["provider"], route_class=ExactRoute)
Account = Annotated[ProviderActor, Depends(provider_account)]
Signer = Annotated[ProviderActor, Depends(signing_provider_account)]


@router.get("", response_model=MyNotes)
async def my_notes(db: Db, actor: Account) -> dict[str, Any]:
    home = await provider_home.provider_home(db, actor)
    return {
        **provider_replies.owner_names(home.provider, home.practice),
        "needs_you": [_row(item) for item in home.needs_you],
        "waiting": [_row(item) for item in home.waiting],
        "done_this_month": home.done_this_month,
    }


@router.get("/notes/{note_id}", response_model=ProviderRequests)
async def note(note_id: str, db: Db, store: Store, actor: Account) -> dict[str, Any]:
    return await provider_replies.requests_view(db, store, actor, note_id=note_id)


@router.get("/notes/{note_id}/document/file", **file_download(PDF_TYPE))
async def document_file(note_id: str, db: Db, store: Store, actor: Account) -> Response:
    pdf = await provider_replies.document_file(db, store, actor, note_id)
    return inline_file(pdf.content, PDF_TYPE, pdf.file_name)


@router.get("/notes/{note_id}/document/words", response_model=DocumentWords)
async def document_words(note_id: str, db: Db, store: Store, actor: Account) -> dict[str, Any]:
    return await provider_replies.document_words(db, store, actor, note_id)


@router.get("/requests/{request_id}/document", response_model=DocumentLink)
async def document(request_id: str, db: Db, store: Store, actor: Account) -> dict[str, str]:
    return {"url": await provider_replies.document_url(db, store, actor, request_id)}


@router.put("/requests/{request_id}/draft", response_model=DraftSaved)
async def save_draft(request_id: str, body: DraftBody, db: Db, actor: Account) -> dict[str, str | None]:
    return {"preview": await provider_replies.save_draft(db, actor, request_id, body)}


@router.post("/signature/drafts", response_model=SignatureView, max_body_size=SIGNATURE_REQUEST_BYTES)
async def signature_draft(body: SignatureDraftBody, db: Db, tools: SigningTools, actor: Signer) -> dict[str, Any]:
    return await provider_replies.draft_signature(db, tools, actor, body)


@router.post("/sign", response_model=SignedSet)
async def sign(body: SignBody, db: Db, mail: Mail, signer: Sealer, actor: Signer) -> dict[str, Any]:
    return await provider_replies.sign_requests(db, mail, signer, actor, body)


@router.post("/level-change", response_model=LevelChangeResult)
async def answer_level_change(
    body: LevelChangeBody, db: Db, mail: Mail, signer: Sealer, actor: Signer
) -> dict[str, str]:
    return await provider_replies.answer_level(db, mail, signer, actor, body)


def _row(row: provider_home.HomeRow) -> dict[str, Any]:
    request, note = row.request, row.note
    return {
        "request_id": request.id,
        "note_id": note.id,
        "purpose": request.purpose,
        "patient": {"name": note.patient_name, "age": note.patient_age, "sex": note.patient_sex},
        "service_date": note.service_date.isoformat(),
        "visit_type": note.visit_type,
        "place_name": row.place_name,
        "questions": len(request.questions),
        "expires_at": request.expires_at.isoformat(),
        "answered_at": provider_replies.moment(request.answered_at),
    }
