from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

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
        analysis.price_snapshot = _with_prices(analysis.price_snapshot or {}, costing.snapshot, prices.today())
    await alert_if_costly(db, note, analysis, added=added)


async def add_unfinished_spend(
    db: AsyncSession, analysis: Analysis, replies: Sequence[ModelReply], prices: PriceBook
) -> None:
    if not replies:
        return
    analysis.model = analysis.model or replies[-1].model
    await add_spend(db, analysis, await db.get_one(Note, analysis.note_id), replies, prices)


def _with_prices(kept: Mapping[str, Any], used: Mapping[str, Any], day: date) -> dict[str, Any]:
    added = {}
    for model, price in used.items():
        held = [known for name, known in kept.items() if name == model or name.startswith(f"{model}@")]
        if price not in held:
            added[f"{model}@{day.isoformat()}" if held else model] = price
    return {**added, **kept}
