from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import Note
from app.models.quality import AuditProject
from app.models.review_rounds import SAMPLED_GROUPS, ReviewRound, RoundNote
from app.models.tables import AUDITED
from app.services.audit_projects import project_to_review
from app.services.review_rounds import open_round, percent_for, waiting_count
from app.services.visit_level_shares import provider_names
from app.services.worklists import failed_count, group_counts, lane_counts

__all__ = ["project_review"]


async def project_review(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_to_review(db, actor, project_id)
    practice_id = actor.practice_id
    provider = (await provider_names(db, practice_id)).get(project.provider_id, "")
    return {
        **_heading(project, provider),
        "lanes": await lane_counts(db, practice_id, project_id=project.id),
        "groups": await group_counts(db, practice_id, project_id=project.id),
        "failed": await failed_count(db, practice_id, project_id=project.id),
        "audited": await _audited(db, project.id),
        "rounds": [await _round(db, actor, project.id, group) for group in SAMPLED_GROUPS],
    }


def _heading(project: AuditProject, provider: str) -> dict[str, Any]:
    return {
        "id": project.id,
        "name": project.name,
        "provider_name": provider,
        "starts_on": project.starts_on.isoformat(),
        "ends_on": project.ends_on.isoformat(),
        "billed_codes": project.billed_codes,
        "status": project.status,
    }


async def _audited(db: AsyncSession, project_id: str) -> int:
    query = select(func.count()).select_from(Note).where(Note.project_id == project_id, Note.status == AUDITED)
    return await db.scalar(query) or 0


async def _round(db: AsyncSession, actor: Actor, project_id: str, group: str) -> dict[str, Any]:
    practice = actor.own_practice
    round_ = await open_round(db, practice.id, group, project_id=project_id)
    counts = await _round_counts(db, round_) if round_ else (0, 0, 0)
    return {
        "level_group": group,
        "percent": percent_for(practice, group),
        "waiting": await waiting_count(db, practice.id, group, project_id=project_id),
        "status": round_.status if round_ else None,
        "notes": counts[0],
        "samples": counts[1],
        "checked": counts[2],
    }


async def _round_counts(db: AsyncSession, round_: ReviewRound) -> tuple[int, int, int]:
    live = RoundNote.released_at.is_(None)
    row = await db.execute(
        select(
            func.count().filter(live),
            func.count().filter(RoundNote.sampled.is_(True)),
            func.count().filter(RoundNote.sampled.is_(True), RoundNote.result.is_not(None)),
        ).where(RoundNote.round_id == round_.id)
    )
    notes, samples, checked = row.one()
    return int(notes), int(samples), int(checked)
