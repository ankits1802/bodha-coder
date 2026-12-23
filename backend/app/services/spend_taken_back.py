from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelReply
from app.core.model_prices import PriceBook
from app.models.rule_answers import AuditRuleCheck
from app.models.source_files import SourceRead
from app.services.claimed_jobs import add_job_spend

__all__ = ["add_spend_taken_back"]


async def add_spend_taken_back(
    db: AsyncSession,
    kind: type[AuditRuleCheck] | type[SourceRead],
    job_id: str,
    *,
    replies: Sequence[ModelReply],
    prices: PriceBook,
) -> None:
    add_job_spend(await db.get_one(kind, job_id, populate_existing=True), replies, prices)
    await db.commit()
