from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.claim_rules import claim_flags
from app.codes.credentials import is_physician
from app.codes.em import MDM_LEVELS
from app.codes.fees import fee_schedule_for
from app.codes.icd import release_for
from app.codes.icd_conventions import conventions_for, icd_flags
from app.codes.ncci import NcciTables, PairEdit, ncci_tables
from app.codes.nursing_stays import EarlierVisit, initial_nursing_visits, repeated_initial_visit
from app.codes.payer_rules import PayerClaim, PayerFlag, payer_flags, payer_for
from app.codes.same_day import same_day_flags
from app.models import VOIDED, Note, Practice, Provider
from app.services.audit_guard import in_scope
from app.services.finding import VISIT_KIND, Finding
from app.services.payers import listed_payer
from app.services.remittance_matching import same_patient
from app.services.visit_levels import visit_codes
from app.services.visit_lines import visit_lines

__all__ = ["edits_for", "flags_for", "needs_a_person", "stay_history", "visit_mdm"]

DENIAL = "denial"
EXCLUDES1_PAIR = "excludes1_pair"
HISTORY_COLUMNS = (
    Note.id,
    Note.patient_name,
    Note.patient_birth_date,
    Note.service_date,
    Note.place_code,
    Note.provider_id,
)


async def needs_a_person(db: AsyncSession, note: Note, codes: tuple[Code, ...], findings: Iterable[Finding]) -> bool:
    if len(visit_lines(codes)) > 1:
        return True
    tables = await asyncio.to_thread(ncci_tables)
    if tables.covers(note.service_date) and any(
        not isinstance(edit, PairEdit) or edit.bypassed_by is None
        for edit in tables.claim_edits(codes, note.service_date)
    ):
        return True
    provider = await db.get_one(Provider, note.provider_id)
    practice = await db.get_one(Practice, note.practice_id)
    flags = await flags_for(db, note, provider, listed_payer(practice, note.payer), codes, findings=findings)
    return any(flag.severity == DENIAL or flag.rule == EXCLUDES1_PAIR for flag in flags)


async def flags_for(
    db: AsyncSession,
    note: Note,
    provider: Provider,
    payer: Mapping[str, Any] | None,
    codes: tuple[Code, ...],
    *,
    findings: Iterable[Finding],
) -> list[PayerFlag]:
    facts = PayerClaim(codes, note.patient_age, _supervised_nonphysician(provider), _zero_day_global(codes, note))
    kind = payer_for(payer.get("plan_type"), payer.get("name")) if payer else None
    flags = payer_flags(facts, kind, note.place_code, note.service_date) if kind else []
    flags += claim_flags(codes, note.place_code, note.service_date)
    flags += await _history_flags(db, note, provider, codes, visit_mdm(findings))
    return flags + _diagnosis_flags(codes, note)


def edits_for(tables: NcciTables, codes: tuple[Code, ...], note: Note) -> list[dict[str, object]]:
    if not tables.covers(note.service_date):
        return []
    return [edit.as_json() for edit in tables.claim_edits(codes, note.service_date)]


async def stay_history(db: AsyncSession, note: Note, *, since: date | None = None) -> list[EarlierVisit]:
    if not note.patient_name:
        return []
    window = (Note.service_date >= since,) if since is not None else ()
    rows = await db.execute(
        select(*HISTORY_COLUMNS, Provider.specialty)
        .join(Provider, Provider.id == Note.provider_id)
        .where(
            Note.practice_id == note.practice_id,
            in_scope(note.project_id),
            Note.id != note.id,
            Note.status != VOIDED,
            Note.patient_name.is_not(None),
            Note.service_date <= note.service_date,
            *window,
        )
    )
    same = [
        row
        for row in rows.all()
        if same_patient(note.patient_name, note.patient_birth_date, row.patient_name, row.patient_birth_date)
    ]
    codes = await visit_codes(db, [row.id for row in same])
    return [
        EarlierVisit(row.service_date, row.place_code, codes[row.id], row.specialty, row.provider_id)
        for row in same
        if row.id in codes
    ]


async def _history_flags(
    db: AsyncSession, note: Note, provider: Provider, codes: tuple[Code, ...], mdm: str | None
) -> list[PayerFlag]:
    admitted = bool(initial_nursing_visits(codes, note.place_code))
    history = await stay_history(db, note, since=None if admitted else note.service_date)
    if not history:
        return []
    repeated = repeated_initial_visit(
        codes, note.place_code, note.service_date, history, specialty=provider.specialty, mdm=mdm
    )
    same_day = same_day_flags(
        codes, note.place_code, note.service_date, history, provider=note.provider_id, specialty=provider.specialty
    )
    return [*([repeated] if repeated else []), *same_day]


def visit_mdm(findings: Iterable[Finding]) -> str | None:
    level = next((finding.detail.get("mdm_level") for finding in findings if finding.kind == VISIT_KIND), None)
    return level if level in MDM_LEVELS else None


def _diagnosis_flags(codes: tuple[Code, ...], note: Note) -> list[PayerFlag]:
    release = release_for(note.service_date)
    conventions = conventions_for(release) if release is not None else None
    return icd_flags(codes, conventions) if conventions is not None else []


def _zero_day_global(codes: tuple[Code, ...], note: Note) -> frozenset[str]:
    schedule = fee_schedule_for(note.service_date)
    if schedule is None:
        return frozenset()
    return frozenset(code.code for code in codes if code.type == "CPT" and schedule.is_zero_day_global(code.code))


def _supervised_nonphysician(provider: Provider) -> bool:
    details = provider.details or {}
    return not is_physician(provider.credential) and bool(details.get("supervising_physician"))
