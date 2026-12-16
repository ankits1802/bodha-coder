from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelReply
from app.core.model_prices import PriceBook
from app.models import Analysis, Note
from app.services.costly_notes import alert_if_costly

__all__ = ["add_spend", "add_unfinished_spend"]


async def add_spend(
    db: AsyncSession, analysis: Analysis, note: Note, replies: Sequence[ModelReply], prices: PriceBook
) -> None:
    analysis.input_tokens = (analysis.input_tokens or 0) + sum(reply.input_tokens for reply in replies)
    analysis.output_tokens = (analysis.output_tokens or 0) + sum(reply.output_tokens for reply in replies)
    costing = prices.costing(replies)
    added = costing.microusd if costing is not None else 0
    if costing is not None:
        analysis.cost_microusd = (analysis.cost_microusd or 0) + costing.microusd
        analysis.price_snapshot = {**(analysis.price_snapshot or {}), **costing.snapshot}
    await alert_if_costly(db, note, analysis, added=added)


async def add_unfinished_spend(
    db: AsyncSession, analysis: Analysis, replies: Sequence[ModelReply], prices: PriceBook
) -> None:
    if not replies:
        return
    analysis.model = analysis.model or replies[-1].model
    await add_spend(db, analysis, await db.get_one(Note, analysis.note_id), replies, prices)
