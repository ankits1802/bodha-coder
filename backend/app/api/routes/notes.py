from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response

from app.api.blinding import SightedDecider, SightedReader, sighted
from app.api.bodies import (
    ApproveBody,
    AssignBody,
    BilledBody,
    BulkApproveBody,
    BulkReopenBody,
    ComplianceBody,
    DecisionsBody,
    FlagBody,
    OverrideBody,
    PayerChoiceBody,
    PointersBody,
    RestoreNoteBody,
    RetryBody,
    SeparateVisitsBody,
    VisitTypeBody,
    VoidNotesBody,
)
from app.api.body_limits import FILE_REQUEST_BYTES, ONE_FILE_FORM
from app.api.request_bodies import (
    AskAgainBody,
    AskBody,
    CancelRequestBody,
    FixChoiceBody,
    RemindBody,
    RemindNotesBody,
    WrittenBody,
)
from app.api.responses.base import DocumentLink, ExactRoute, file_download, inline_file, private_attachment
from app.api.responses.document_words import DocumentWords
from app.api.responses.note_actions import (
    ApprovedNotes,
    AssignedNotes,
    ClaimPointers,
    ComplianceOutcome,
    NoteLane,
    NotePayer,
    NoteState,
    QueuedNotes,
    RemindedNotes,
    ReminderSent,
    ReopenedNotes,
    RequestCancelled,
    RequestCreated,
    VoidedNotes,
)
from app.api.responses.notes import NoteDetail
from app.api.wiring import Fields, Icd, Mail, Sealer, Store
from app.core.deps import Actor, Db, require
from app.core.roles import (
    ADMINS,
    APPROVERS,
    ASSIGNERS,
    COMPLIANCE,
    DECIDERS,
    NOTE_KEEPERS,
    PAYER_SETTERS,
    QUERY_SENDERS,
    REQUEST_MANAGERS,
)
from app.services import (
    addenda,
    approval,
    assignment,
    claim_lines,
    fix_choices,
    note_changes,
    note_view,
    note_voids,
    reminders,
    review_actions,
    separate_visits,
)
from app.services.fix_choices import FixInput
from app.services.note_files import DOCX_TYPE, PDF_TYPE
from app.services.override_reasons import OverrideReason, checked_reason
from app.services.records import NewDocument, replace_document
from app.services.written_questions import WrittenInput

router = APIRouter(prefix="/notes", tags=["notes"], route_class=ExactRoute)
Decider = Annotated[Actor, Depends(require(*DECIDERS))]
Approver = Annotated[Actor, Depends(require(*APPROVERS))]
SightedApprover = Annotated[Actor, Depends(sighted(*APPROVERS))]


def override(body: OverrideBody) -> OverrideReason:
    return checked_reason(body.reason, body.note)


@router.get("/{note_id}", response_model=NoteDetail)
async def detail(note_id: str, db: Db, actor: SightedReader, store: Store) -> dict[str, Any]:
    return await note_view.note_detail(db, store, actor, note_id)


@router.get("/{note_id}/state", response_model=NoteState)
async def state(note_id: str, db: Db, actor: SightedReader) -> dict[str, str]:
    return {"status": (await review_actions.note_for(db, actor, note_id)).status}


@router.get("/{note_id}/document", response_model=DocumentLink)
async def document(note_id: str, db: Db, actor: SightedReader, store: Store) -> dict[str, str]:
    return {"url": await note_view.pdf_link(db, store, actor, note_id)}


@router.get("/{note_id}/document/file", **file_download(PDF_TYPE))
async def document_file(note_id: str, db: Db, actor: SightedReader, store: Store) -> Response:
    pdf = await note_view.pdf_file(db, store, actor, note_id)
    return inline_file(pdf.content, PDF_TYPE, pdf.file_name)


@router.get("/{note_id}/document/words", response_model=DocumentWords)
async def document_words(note_id: str, db: Db, actor: SightedReader, store: Store) -> dict[str, Any]:
    return await note_view.pdf_words(db, store, actor, note_id)


@router.get("/{note_id}/document/original", **file_download(DOCX_TYPE))
async def word_original(note_id: str, db: Db, actor: SightedReader, store: Store) -> Response:
    original = await note_view.word_file(db, store, actor, note_id)
    return private_attachment(original.content, DOCX_TYPE, original.file_name)


@router.post(
    "/{note_id}/document", response_model=NoteState, max_body_size=FILE_REQUEST_BYTES, form_limits=ONE_FILE_FORM
)
async def replace_pdf(
    note_id: str,
    file: Annotated[UploadFile, File()],
    db: Db,
    store: Store,
    actor: Annotated[Actor, Depends(require(*NOTE_KEEPERS))],
    *,
    fields: Fields,
) -> dict[str, str]:
    document = NewDocument(file.filename or "document.pdf", await file.read())
    note = await replace_document(db, store, actor, note_id, document, fields=fields)
    return {"status": note.status}


@router.put("/{note_id}/decisions", response_model=NoteDetail)
async def decide(note_id: str, body: DecisionsBody, db: Db, actor: SightedDecider, store: Store) -> dict[str, Any]:
    reasons = {key: override(reason) for key, reason in body.reasons.items()}
    await review_actions.decide(db, actor, note_id, body.choices, reasons, analysis_id=body.analysis_id)
    return await note_view.note_detail(db, store, actor, note_id)


@router.put("/{note_id}/billed-codes", response_model=NoteDetail)
async def billed_codes(
    note_id: str, body: BilledBody, db: Db, actor: SightedDecider, icd: Icd, *, store: Store
) -> dict[str, Any]:
    await review_actions.update_billed(db, actor, note_id, body.codes, icd, reason=override(body.reason))
    return await note_view.note_detail(db, store, actor, note_id)


@router.get("/{note_id}/pointers", response_model=ClaimPointers)
async def pointers(note_id: str, db: Db, actor: SightedReader) -> dict[str, Any]:
    return await claim_lines.note_pointers(db, actor, note_id)


@router.put("/{note_id}/pointers", response_model=ClaimPointers)
async def link_diagnoses(note_id: str, body: PointersBody, db: Db, actor: SightedDecider) -> dict[str, Any]:
    lines = [(line.code, line.pointers) for line in body.lines]
    await review_actions.save_pointers(db, actor, note_id, lines, override(body.reason))
    return await claim_lines.note_pointers(db, actor, note_id)


@router.post("/{note_id}/approve", response_model=NoteState)
async def approve(
    note_id: str, db: Db, mail: Mail, signer: Sealer, actor: Approver, *, body: ApproveBody | None = None
) -> dict[str, str]:
    seen = body.claim_version if body else None
    note = await approval.approve(db, mail, signer, actor, note_id, claim_seen=seen)
    return {"status": note.status}


@router.post("/approve", response_model=ApprovedNotes)
async def approve_many(
    body: BulkApproveBody, db: Db, mail: Mail, signer: Sealer, actor: Approver
) -> dict[str, list[str]]:
    return {"approved": await approval.approve_many(db, mail, signer, actor, body.note_ids, readings=body.readings)}


@router.post("/assign", response_model=AssignedNotes)
async def assign(
    body: AssignBody, db: Db, actor: Annotated[Actor, Depends(require(*ASSIGNERS))]
) -> dict[str, list[str]]:
    return {"assigned": await assignment.assign_notes(db, actor, body.note_ids, body.user_id)}


@router.post("/{note_id}/flag", response_model=NoteLane)
async def flag(note_id: str, body: FlagBody, db: Db, actor: Decider) -> dict[str, str | None]:
    note = await review_actions.flag(db, actor, note_id, body.reason)
    return {"lane": note.lane}


@router.post("/{note_id}/compliance", response_model=ComplianceOutcome)
async def compliance(
    note_id: str,
    body: ComplianceBody,
    db: Db,
    mail: Mail,
    *,
    signer: Sealer,
    actor: Annotated[Actor, Depends(require(*COMPLIANCE))],
) -> dict[str, str | None]:
    kept = override(body.override) if body.override else None
    note = await approval.compliance_decision(
        db,
        mail,
        signer,
        actor,
        note_id,
        decision=body.decision,
        reason=body.reason,
        override=kept,
        claim_seen=body.claim_version,
    )
    return {"status": note.status, "lane": note.lane}


@router.post("/void", response_model=VoidedNotes)
async def void_notes(
    body: VoidNotesBody, db: Db, actor: Annotated[Actor, Depends(require(*NOTE_KEEPERS))]
) -> dict[str, list[str]]:
    return {"voided": await note_voids.void_notes(db, actor, body.note_ids, body.reason)}


@router.post("/{note_id}/restore", response_model=NoteState)
async def restore(
    note_id: str, body: RestoreNoteBody, db: Db, actor: Annotated[Actor, Depends(require(*ADMINS))]
) -> dict[str, str]:
    note = await note_voids.restore_note(db, actor, note_id, body.reason)
    return {"status": note.status}


@router.post("/{note_id}/separate-visits", response_model=NoteDetail)
async def separate(
    note_id: str, body: SeparateVisitsBody, db: Db, actor: SightedApprover, store: Store
) -> dict[str, Any]:
    await separate_visits.confirm_separate_visits(db, actor, note_id, body.other_note_id, body.reason)
    return await note_view.note_detail(db, store, actor, note_id)


@router.put("/{note_id}/visit-type", response_model=NoteState)
async def change_visit_type(
    note_id: str, body: VisitTypeBody, db: Db, actor: Annotated[Actor, Depends(require(*NOTE_KEEPERS))]
) -> dict[str, str]:
    note = await note_changes.change_visit_type(db, actor, note_id, body.visit_type)
    return {"status": note.status}


@router.put("/{note_id}/payer", response_model=NotePayer)
async def set_payer(
    note_id: str, body: PayerChoiceBody, db: Db, actor: Annotated[Actor, Depends(require(*PAYER_SETTERS))]
) -> dict[str, str | None]:
    note = await note_changes.set_payer(db, actor, note_id, body.payer)
    return {"payer": note.payer}


@router.post("/{note_id}/cancel-request", response_model=RequestCancelled)
async def cancel_request(
    note_id: str,
    db: Db,
    actor: Annotated[Actor, Depends(require(*REQUEST_MANAGERS))],
    body: CancelRequestBody | None = None,
) -> dict[str, str]:
    note = await note_changes.cancel_request(db, actor, note_id, body.request_id if body else None)
    return {"lane": note.lane or ""}


@router.post("/{note_id}/reopen", response_model=NoteState)
async def reopen(note_id: str, db: Db, actor: Approver) -> dict[str, str]:
    note = await review_actions.reopen(db, actor, note_id)
    return {"status": note.status}


@router.post("/reopen", response_model=ReopenedNotes)
async def reopen_many(body: BulkReopenBody, db: Db, actor: Approver) -> dict[str, list[str]]:
    return {"reopened": await review_actions.reopen_many(db, actor, body.note_ids)}


@router.post("/retry", response_model=QueuedNotes)
async def retry_failed(
    body: RetryBody, db: Db, actor: Annotated[Actor, Depends(require(*NOTE_KEEPERS))]
) -> dict[str, list[str]]:
    queued = await review_actions.retry_failed(db, actor, body.note_ids, project_id=body.project_id)
    return {"queued": queued}


@router.post("/{note_id}/retry", response_model=NoteState)
async def retry(note_id: str, db: Db, actor: Annotated[Actor, Depends(require(*NOTE_KEEPERS))]) -> dict[str, str]:
    note = await review_actions.retry(db, actor, note_id)
    return {"status": note.status}


@router.post("/{note_id}/ask", response_model=RequestCreated)
async def ask(
    note_id: str, body: AskBody, db: Db, mail: Mail, actor: Annotated[Actor, Depends(require(*QUERY_SENDERS))]
) -> dict[str, str]:
    edits = [addenda.QuestionEdit(question.key, question.text) for question in body.questions]
    written = [_written(item) for item in body.written]
    request = await addenda.create_request(
        db,
        mail,
        actor,
        note_id,
        edits=edits,
        written=written,
        left_out=body.left_out,
        channel=body.channel,
        hold=body.hold,
    )
    return {"request_id": request.id}


def _written(item: str | WrittenBody) -> WrittenInput:
    if isinstance(item, str):
        return WrittenInput(item)
    if item.fix_key:
        return FixInput(item.text, item.quote, item.fix_key)
    return WrittenInput(item.text, item.quote)


@router.put("/{note_id}/fixes", response_model=NoteDetail)
async def choose_fix(
    note_id: str,
    body: FixChoiceBody,
    db: Db,
    store: Store,
    actor: Annotated[Actor, Depends(sighted(*QUERY_SENDERS))],
) -> dict[str, Any]:
    await fix_choices.choose_fixes(db, actor, note_id, {body.key: body.left_out})
    return await note_view.note_detail(db, store, actor, note_id)


@router.post("/{note_id}/ask-again", response_model=RequestCreated)
async def ask_again(
    note_id: str, body: AskAgainBody, db: Db, mail: Mail, actor: Annotated[Actor, Depends(require(*QUERY_SENDERS))]
) -> dict[str, str]:
    request = await addenda.ask_again(db, mail, actor, note_id, body.request_id)
    return {"request_id": request.id}


@router.post("/remind", response_model=RemindedNotes)
async def remind_many(
    body: RemindNotesBody, db: Db, mail: Mail, actor: Annotated[Actor, Depends(require(*REQUEST_MANAGERS))]
) -> dict[str, list[str]]:
    done = await reminders.remind_many(db, mail, actor, body.note_ids)
    return {"reminded": done.reminded, "skipped": done.skipped}


@router.post("/{note_id}/remind", response_model=ReminderSent)
async def remind(
    note_id: str,
    db: Db,
    mail: Mail,
    actor: Annotated[Actor, Depends(require(*REQUEST_MANAGERS))],
    body: RemindBody | None = None,
) -> dict[str, str | bool]:
    chosen = body or RemindBody()
    sent = await reminders.remind(db, mail, actor, note_id, extend=chosen.extend, request_id=chosen.request_id)
    return {
        "expires_at": sent.expires_at.isoformat(),
        "extended": sent.extended,
        "remind_after": sent.remind_after.isoformat(),
    }
