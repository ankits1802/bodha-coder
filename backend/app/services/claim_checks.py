from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.ncci import ncci_tables
from app.core.deps import Actor
from app.models import Provider
from app.services.audit_log import record_access
from app.services.claim_problems import edits_for, flags_for
from app.services.payers import listed_payer
from app.services.placement import current_findings
from app.services.review_actions import current_claim, note_for

__all__ = ["claim_checks"]


async def claim_checks(db: AsyncSession, actor: Actor, note_id: str) -> dict[str, Any]:
    note = await note_for(db, actor, note_id)
    provider = await db.get_one(Provider, note.provider_id)
    codes = await current_claim(db, note)
    tables = await asyncio.to_thread(ncci_tables)
    payer: Mapping[str, Any] | None = listed_payer(actor.practice, note.payer)
    flags = await flags_for(db, note, provider, payer, codes, findings=await current_findings(db, note))
    record_access(db, actor, "checked claim edits", note_id=note.id)
    await db.commit()
    return {
        "ncci": {"quarter": tables.quarter, "covers": tables.covers(note.service_date)},
        "edits": edits_for(tables, codes, note),
        "payer": {"name": payer["name"], "plan_type": payer.get("plan_type")} if payer else None,
        "payer_flags": [flag.as_json() for flag in flags],
    }
