from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.claim_rules import claim_flags
from app.codes.em import MDM_LEVELS
from app.codes.fees import fee_schedule_for
from app.codes.icd import fiscal_year_for
from app.codes.icd_conventions import conventions_for, icd_flags
from app.codes.ncci import NcciTables, ncci_tables
from app.codes.nursing_stays import EarlierVisit, initial_nursing_visits, repeated_initial_visit
from app.codes.payer_rules import PayerClaim, PayerFlag, payer_flags, payer_for
from app.codes.same_day import same_day_flags
from app.core.deps import Actor
from app.models import VOIDED, Note, Provider
from app.services.audit_log import record_access
from app.services.finding import Finding
from app.services.payers import listed_payer
from app.services.placement import current_findings
from app.services.remittance_matching import same_person
from app.services.review_actions import current_claim, note_for
from app.services.visit_levels import visit_codes

__all__ = ["PHYSICIAN_CREDENTIALS", "claim_checks", "edits_for", "stay_history", "visit_mdm"]

PHYSICIAN_CREDENTIALS = frozenset({"MD", "DO"})
VISIT_KIND = "em"
HISTORY_COLUMNS = (
    Note.id,
    Note.patient_name,
    Note.patient_birth_date,
    Note.service_date,
    Note.place_code,
    Note.provider_id,
)


async def claim_checks(db: AsyncSession, actor: Actor, note_id: str) -> dict[str, Any]:
    note = await note_for(db, actor, note_id)
    provider = await db.get_one(Provider, note.provider_id)
    codes = await current_claim(db, note)
    tables = await asyncio.to_thread(ncci_tables)
    payer = _note_payer(actor, note)
    facts = PayerClaim(codes, note.patient_age, _supervised_nonphysician(provider), _zero_day_global(codes, note))
    payer_kind = payer_for(payer.get("plan_type"), payer.get("name")) if payer else None
    flags = payer_flags(facts, payer_kind, note.place_code, note.service_date) if payer_kind else []
    flags += claim_flags(codes, note.place_code)
    flags += await _history_flags(db, note, provider, codes)
    flags += _diagnosis_flags(codes, note)
    record_access(db, actor, "checked claim edits", note_id=note.id)
    await db.commit()
    return {
        "ncci": {"quarter": tables.quarter, "covers": tables.covers(note.service_date)},
        "edits": edits_for(tables, codes, note),
        "payer": {"name": payer["name"], "plan_type": payer.get("plan_type")} if payer else None,
        "payer_flags": [flag.as_json() for flag in flags],
    }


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
            Note.id != note.id,
            Note.status != VOIDED,
            Note.patient_name.is_not(None),
            Note.service_date <= note.service_date,
            *window,
        )
    )
    same = [row for row in rows.all() if _same_patient(note, row.patient_name, row.patient_birth_date)]
    codes = await visit_codes(db, [row.id for row in same])
    return [
        EarlierVisit(row.service_date, row.place_code, codes[row.id], row.specialty, row.provider_id)
        for row in same
        if row.id in codes
    ]


async def _history_flags(db: AsyncSession, note: Note, provider: Provider, codes: tuple[Code, ...]) -> list[PayerFlag]:
    admitted = bool(initial_nursing_visits(codes, note.place_code))
    history = await stay_history(db, note, since=None if admitted else note.service_date)
    if not history:
        return []
    repeated = repeated_initial_visit(
        codes, note.place_code, note.service_date, history, specialty=provider.specialty, mdm=await _visit_mdm(db, note)
    )
    same_day = same_day_flags(
        codes, note.place_code, note.service_date, history, provider=note.provider_id, specialty=provider.specialty
    )
    return [*([repeated] if repeated else []), *same_day]


async def _visit_mdm(db: AsyncSession, note: Note) -> str | None:
    return visit_mdm(await current_findings(db, note))


def visit_mdm(findings: Iterable[Finding]) -> str | None:
    level = next((finding.detail.get("mdm_level") for finding in findings if finding.kind == VISIT_KIND), None)
    return level if level in MDM_LEVELS else None


def _diagnosis_flags(codes: tuple[Code, ...], note: Note) -> list[PayerFlag]:
    conventions = conventions_for(fiscal_year_for(note.service_date))
    return icd_flags(codes, conventions) if conventions is not None else []


def _zero_day_global(codes: tuple[Code, ...], note: Note) -> frozenset[str]:
    schedule = fee_schedule_for(note.service_date)
    if schedule is None:
        return frozenset()
    return frozenset(code.code for code in codes if code.type == "CPT" and schedule.is_zero_day_global(code.code))


def _same_patient(note: Note, name: str, birth_date: date | None) -> bool:
    if note.patient_birth_date and birth_date and note.patient_birth_date != birth_date:
        return False
    return same_person(note.patient_name or "", name)


def _note_payer(actor: Actor, note: Note) -> Mapping[str, Any] | None:
    return listed_payer(actor.practice, note.payer)


def _supervised_nonphysician(provider: Provider) -> bool:
    details = provider.details or {}
    return provider.credential not in PHYSICIAN_CREDENTIALS and bool(details.get("supervising_physician"))
