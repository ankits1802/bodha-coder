from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Analysis, Note, utcnow
from app.models.notes import AUDITED
from app.models.quality import AUDIT_CLOSED, AuditProject
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_guard import outside_audits
from app.services.audit_rows import VisitGroup
from app.services.estimates import money
from app.services.visit_patterns import (
    SEEN_OFTEN_VISITS,
    SHARE_CODE,
    month_shares,
    often_seen_view,
    patient_count,
    patient_visits,
    patients_seen_often,
    share_counts,
    share_of,
    share_view,
    standing_of,
)

__all__ = [
    "AuditFigures",
    "audit_figures",
    "figures_view",
    "minutes_left",
    "project_flags",
    "project_state",
    "project_view",
]

UNREAD_STATUSES = ("queued", "reading")
FAILED = "failed"
RATE_WINDOW = timedelta(minutes=30)
EMPTY, READING, INCOMPLETE, READY, CLOSED = "empty", "reading", "incomplete", "ready", "closed"


@dataclass(frozen=True)
class AuditFigures:
    total: int
    read: int
    failed: int
    unread: int
    audited: int
    level_correct: int
    billed_higher: int
    billed_lower: int
    revert: Decimal
    unpriced: int
    compared: int
    agreed: int


def audit_figures(groups: Sequence[VisitGroup]) -> AuditFigures:
    read = [group for group in groups if group.read]
    outcomes: Counter[str | None] = Counter()
    for group in read:
        outcomes[group.outcome] += group.visits
    differences = [(group.difference(), group.visits) for group in read if group.outcome == BILLED_HIGHER]
    compared = [group for group in read if group.coder and group.bodha]
    return AuditFigures(
        total=sum(group.visits for group in groups),
        read=sum(group.visits for group in read),
        failed=sum(group.visits for group in groups if group.status == FAILED),
        unread=sum(group.visits for group in groups if group.status in UNREAD_STATUSES),
        audited=sum(group.visits for group in groups if group.status == AUDITED),
        level_correct=outcomes[LEVEL_CORRECT],
        billed_higher=outcomes[BILLED_HIGHER],
        billed_lower=outcomes[BILLED_LOWER],
        revert=sum((-found * visits for found, visits in differences if found is not None and found < 0), Decimal(0)),
        unpriced=sum(visits for found, visits in differences if found is None),
        compared=sum(group.visits for group in compared),
        agreed=sum(group.visits for group in compared if group.coder == group.bodha),
    )


def figures_view(figures: AuditFigures) -> dict[str, Any]:
    return {
        "total": figures.total,
        "read": figures.read,
        "failed": figures.failed,
        "unread": figures.unread,
        "audited": figures.audited,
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
    if figures.unread:
        return READING
    return INCOMPLETE if figures.failed else READY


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


async def project_flags(db: AsyncSession, project: AuditProject, provider_name: str) -> dict[str, Any]:
    names = {project.provider_id: provider_name}
    seen = patients_seen_often(await patient_visits(db, Note.project_id == project.id))
    share = None if project.billed_codes is not None else await _project_share(db, project)
    return {
        "threshold": SEEN_OFTEN_VISITS,
        "seen_often": [often_seen_view(item, names) for item in seen],
        "patients": patient_count(seen),
        "share": share,
    }


async def _project_share(db: AsyncSession, project: AuditProject) -> dict[str, Any]:
    counts = await share_counts(db, Note.project_id == project.id)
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
