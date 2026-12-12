from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.core.calendar import month_of
from app.models import VOIDED, Analysis, Note, Suggestion, utcnow
from app.models.quality import AUDIT_CLOSED, AuditCoderLevel, AuditProject
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_guard import outside_audits
from app.services.estimates import estimate_difference, money
from app.services.finding import VISIT_KIND
from app.services.same_visits import READ_STATUSES
from app.services.visit_patterns import (
    SEEN_OFTEN_VISITS,
    SHARE_CODE,
    SHARE_FAMILY_CODES,
    PatientVisit,
    ShareCount,
    month_shares,
    often_seen_view,
    patients_seen_often,
    share_counts,
    share_of,
    share_view,
    standing_of,
)

__all__ = [
    "AuditFigures",
    "AuditVisit",
    "audit_figures",
    "audit_visits",
    "figures_view",
    "latest_coder_levels",
    "minutes_left",
    "project_flags",
    "project_state",
    "project_view",
]

UNREAD_STATUSES = ("queued", "reading")
FAILED = "failed"
RATE_WINDOW = timedelta(minutes=30)
EMPTY, READING, READY, CLOSED = "empty", "reading", "ready", "closed"
SUPPORTED_ACTIONS = ("lower", "raise", "replace", "add")
KEEP = "keep"


@dataclass(frozen=True)
class AuditVisit:
    note_id: str
    service_date: date
    patient_name: str | None
    birth_date: date | None
    file_name: str
    status: str
    level_group: str | None
    place_code: str
    analysis_id: str | None
    billed: str | None
    action: str | None
    suggested: str | None
    coder: str | None = None

    @property
    def read(self) -> bool:
        return self.status in READ_STATUSES and self.analysis_id is not None

    @property
    def bodha(self) -> str | None:
        if self.action == KEEP:
            return self.suggested or self.billed
        return self.suggested if self.action in SUPPORTED_ACTIONS else None

    def difference(self) -> Decimal | None:
        bodha = self.bodha
        if not self.billed or not bodha:
            return None
        if bodha == self.billed:
            return Decimal(0)
        return estimate_difference(
            (Code(bodha, "CPT"),), (Code(self.billed, "CPT"),), self.place_code, self.service_date
        )


@dataclass(frozen=True)
class AuditFigures:
    total: int
    read: int
    failed: int
    unread: int
    level_correct: int
    billed_higher: int
    billed_lower: int
    revert: Decimal
    unpriced: int
    compared: int
    agreed: int


async def audit_visits(db: AsyncSession, project: AuditProject) -> list[AuditVisit]:
    visit = and_(Suggestion.analysis_id == Note.current_analysis_id, Suggestion.kind == VISIT_KIND)
    rows = await db.execute(
        select(
            Note.id,
            Note.service_date,
            Note.patient_name,
            Note.patient_birth_date,
            Note.file_name,
            Note.status,
            Note.level_group,
            Note.place_code,
            Note.current_analysis_id,
            Suggestion.code_before,
            Suggestion.action,
            Suggestion.code_after,
        )
        .outerjoin(Suggestion, visit)
        .where(Note.project_id == project.id, Note.status != VOIDED)
        .order_by(Note.service_date, Note.patient_name, Note.id)
    )
    coder = await latest_coder_levels(db, project.id)
    return [AuditVisit(*row, coder=coder.get(row[0])) for row in rows.tuples()]


async def latest_coder_levels(db: AsyncSession, project_id: str) -> dict[str, str]:
    rows = await db.execute(
        select(AuditCoderLevel.note_id, AuditCoderLevel.code)
        .where(AuditCoderLevel.project_id == project_id)
        .order_by(AuditCoderLevel.note_id, AuditCoderLevel.created_at.desc(), AuditCoderLevel.id.desc())
        .distinct(AuditCoderLevel.note_id)
    )
    return dict(rows.tuples().all())


def audit_figures(visits: Sequence[AuditVisit]) -> AuditFigures:
    read = [visit for visit in visits if visit.read]
    groups = Counter(visit.level_group for visit in read)
    differences = [visit.difference() for visit in read if visit.level_group == BILLED_HIGHER]
    compared = [visit for visit in read if visit.coder and visit.bodha]
    return AuditFigures(
        total=len(visits),
        read=len(read),
        failed=sum(visit.status == FAILED for visit in visits),
        unread=sum(visit.status in UNREAD_STATUSES for visit in visits),
        level_correct=groups[LEVEL_CORRECT],
        billed_higher=groups[BILLED_HIGHER],
        billed_lower=groups[BILLED_LOWER],
        revert=sum((-found for found in differences if found is not None and found < 0), Decimal(0)),
        unpriced=sum(found is None for found in differences),
        compared=len(compared),
        agreed=sum(visit.coder == visit.bodha for visit in compared),
    )


def figures_view(figures: AuditFigures) -> dict[str, Any]:
    return {
        "total": figures.total,
        "read": figures.read,
        "failed": figures.failed,
        "unread": figures.unread,
        "level_correct": figures.level_correct,
        "billed_higher": figures.billed_higher,
        "billed_lower": figures.billed_lower,
        "revert": money(figures.revert),
        "unpriced": figures.unpriced,
        "compared": figures.compared,
        "agreed": figures.agreed,
    }


def project_state(project: AuditProject, figures: AuditFigures) -> str:
    if project.status == AUDIT_CLOSED:
        return CLOSED
    if figures.total == 0:
        return EMPTY
    return READING if figures.unread else READY


def project_view(project: AuditProject, provider_name: str, figures: AuditFigures) -> dict[str, Any]:
    return {
        "id": project.id,
        "name": project.name,
        "provider_id": project.provider_id,
        "provider_name": provider_name,
        "starts_on": project.starts_on.isoformat(),
        "ends_on": project.ends_on.isoformat(),
        "billed_codes": project.billed_codes,
        "status": project.status,
        "state": project_state(project, figures),
        "created_at": project.created_at.isoformat(),
        "figures": figures_view(figures),
    }


async def minutes_left(db: AsyncSession, project_id: str, unread: int) -> int | None:
    if unread == 0:
        return 0
    finished = await db.scalar(
        select(func.count(Analysis.id))
        .join(Note, Note.id == Analysis.note_id)
        .where(Note.project_id == project_id, Analysis.finished_at >= utcnow() - RATE_WINDOW)
    )
    if not finished:
        return None
    return math.ceil(unread * RATE_WINDOW.total_seconds() / 60 / finished)


async def project_flags(
    db: AsyncSession, project: AuditProject, visits: Sequence[AuditVisit], provider_name: str
) -> dict[str, Any]:
    people = [
        PatientVisit(visit.note_id, project.provider_id, visit.service_date, visit.patient_name, visit.birth_date)
        for visit in visits
    ]
    names = {project.provider_id: provider_name}
    seen = patients_seen_often(people)
    share = None if project.billed_codes is not None else await _project_share(db, project, visits)
    return {
        "threshold": SEEN_OFTEN_VISITS,
        "seen_often": [often_seen_view(item, names) for item in seen],
        "share": share,
    }


async def _project_share(db: AsyncSession, project: AuditProject, visits: Sequence[AuditVisit]) -> dict[str, Any]:
    counts = [
        ShareCount(project.provider_id, month_of(visit.service_date), visit.billed or "", 1)
        for visit in visits
        if visit.billed in SHARE_FAMILY_CODES
    ]
    practice = share_of(
        await share_counts(
            db,
            Note.practice_id == project.practice_id,
            outside_audits(),
            Note.service_date >= project.starts_on,
            Note.service_date <= project.ends_on,
        )
    )
    own = share_of(counts)
    return {
        "code": SHARE_CODE,
        "project": share_view(own),
        "practice": share_view(practice),
        "standing": standing_of(own, practice),
        "months": month_shares(counts),
    }
