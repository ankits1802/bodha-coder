from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quality import AuditRuleJob
from app.services.rule_checks import reevaluate_project

__all__ = [
    "RuleJobClaim",
    "claim_rule_job",
    "finish_rule_job",
    "practice_rules_pending",
    "request_reevaluation",
    "rules_pending",
]


@dataclass(frozen=True)
class RuleJobClaim:
    project_id: str
    job_ids: tuple[str, ...]


def request_reevaluation(db: AsyncSession, practice_id: str, project_ids: Iterable[str]) -> None:
    db.add_all(AuditRuleJob(practice_id=practice_id, project_id=project_id) for project_id in project_ids)


async def rules_pending(db: AsyncSession, project_id: str) -> bool:
    return bool(await db.scalar(select(exists().where(AuditRuleJob.project_id == project_id))))


async def practice_rules_pending(db: AsyncSession, practice_id: str) -> bool:
    return bool(await db.scalar(select(exists().where(AuditRuleJob.practice_id == practice_id))))


async def claim_rule_job(db: AsyncSession, *, skip: Collection[str] = ()) -> RuleJobClaim | None:
    first = await db.scalar(
        select(AuditRuleJob.project_id)
        .where(AuditRuleJob.project_id.not_in(list(skip)))
        .order_by(AuditRuleJob.created_at, AuditRuleJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if first is None:
        return None
    claimed = await db.scalars(
        select(AuditRuleJob.id).where(AuditRuleJob.project_id == first).with_for_update(skip_locked=True)
    )
    return RuleJobClaim(first, tuple(claimed.all()))


async def finish_rule_job(db: AsyncSession, claim: RuleJobClaim) -> None:
    await reevaluate_project(db, claim.project_id)
    await db.execute(delete(AuditRuleJob).where(AuditRuleJob.id.in_(claim.job_ids)))
    await db.commit()
