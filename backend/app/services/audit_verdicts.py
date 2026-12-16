from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, Subquery, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code, format_code_list
from app.codes.em import is_em_code
from app.core.errors import Conflict
from app.models import Note
from app.models.quality import AuditVerdict
from app.models.tables import AUDITED
from app.services.audit_guard import is_audit_note
from app.services.claim_snapshots import Approver, decision_records
from app.services.finding import Finding

__all__ = [
    "AUDITED_ACTION",
    "AUDITED_HEADLINE",
    "NOT_AN_AUDIT_NOTE",
    "Verdict",
    "current_verdict",
    "latest_verdicts",
    "latest_visit_codes",
    "record_verdict",
    "verdict_detail",
    "verdict_view",
    "visit_code_of",
]

AUDITED_HEADLINE = "Audited"
AUDITED_ACTION = "confirmed audit level"
NOT_AN_AUDIT_NOTE = "only a note of a bulk audit takes an audit verdict"
DETAIL_LENGTH = 300
LATEST_VERDICT = "latest_verdict"


@dataclass(frozen=True)
class Verdict:
    reason: str
    round_id: str | None = None


def visit_code_of(codes: Sequence[Code]) -> str | None:
    return next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), None)


async def record_verdict(
    db: AsyncSession, note: Note, codes: Sequence[Code], findings: Sequence[Finding], *, by: Approver, verdict: Verdict
) -> AuditVerdict:
    if not is_audit_note(note):
        raise Conflict(NOT_AN_AUDIT_NOTE)
    row = AuditVerdict(
        practice_id=note.practice_id,
        project_id=note.project_id,
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        visit_code=visit_code_of(codes),
        codes=[code.as_json() for code in codes],
        decisions=await decision_records(db, note, findings),
        reason=verdict.reason,
        round_id=verdict.round_id,
        decided_by=by.id,
        decider_name=by.name,
        decider_role=by.role,
    )
    db.add(row)
    note.status, note.lane, note.lane_reason, note.headline = AUDITED, None, None, AUDITED_HEADLINE
    note.returned_at = None
    await db.flush()
    return row


def verdict_detail(row: AuditVerdict) -> str:
    codes = format_code_list(tuple(Code.from_json(item) for item in row.codes))
    return f"{codes} · {row.reason}"[:DETAIL_LENGTH]


async def latest_verdicts(db: AsyncSession, note_ids: Sequence[str]) -> dict[str, AuditVerdict]:
    if not note_ids:
        return {}
    rows = await db.scalars(
        select(AuditVerdict)
        .where(AuditVerdict.note_id.in_(note_ids))
        .order_by(AuditVerdict.note_id, AuditVerdict.created_at.desc(), AuditVerdict.id.desc())
        .distinct(AuditVerdict.note_id)
    )
    return {row.note_id: row for row in rows}


async def current_verdict(db: AsyncSession, note: Note) -> AuditVerdict | None:
    if note.status != AUDITED:
        return None
    return (await latest_verdicts(db, [note.id])).get(note.id)


def verdict_view(row: AuditVerdict) -> dict[str, Any]:
    return {
        "code": row.visit_code,
        "codes": [Code.from_json(item).label() for item in row.codes],
        "reason": row.reason,
        "by": row.decider_name,
        "at": row.created_at.isoformat(),
    }


def latest_visit_codes(note_ids: Select[tuple[str]]) -> Subquery:
    return (
        select(AuditVerdict.note_id, AuditVerdict.visit_code)
        .where(AuditVerdict.note_id.in_(note_ids))
        .order_by(AuditVerdict.note_id, AuditVerdict.created_at.desc(), AuditVerdict.id.desc())
        .distinct(AuditVerdict.note_id)
        .subquery(LATEST_VERDICT)
    )
