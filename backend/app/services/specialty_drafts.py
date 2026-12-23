from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient
from app.ai.rule_drafts import drafted_params
from app.codes.project_rules import checked_params
from app.core.deps import Actor
from app.core.model_prices import PriceBook
from app.models.quality import RULE_SOURCE_LENGTH
from app.services.audit_log import record_access
from app.services.rule_drafts import ask_apart
from app.services.specialty_lists import refuse_while_off

__all__ = ["draft_list_rules"]

DRAFTED = "drafted specialty rules"


async def draft_list_rules(
    db: AsyncSession, actor: Actor, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    refuse_while_off(actor)
    outcome, unmapped = await ask_apart(db, actor, text, client=client, prices=prices)
    rules = [
        {
            "kind": drafted.kind,
            "params": checked_params(drafted.kind, drafted_params(drafted)),
            "source": drafted.source[:RULE_SOURCE_LENGTH],
        }
        for _, drafted in outcome.rules
    ]
    record_access(db, actor, DRAFTED, detail=f"{len(rules)} proposed")
    await db.commit()
    return {"rules": rules, "unmapped": unmapped}
