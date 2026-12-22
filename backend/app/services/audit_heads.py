from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_listing import ListingStore
from app.core.db import exclusive_job
from app.core.logging import log_counts
from app.models import AccessLog, Activity, AuditChainAnchor, Practice
from app.services.audit_chain import practice_of_chain, read_chains

__all__ = ["BROKEN_CHAINS_METRIC", "HEADS_FOLDER", "ChainHead", "check_audit_chains"]

logger = logging.getLogger("bodha.audit")
BROKEN_CHAINS_METRIC = "BrokenAuditChains"
HEADS_FOLDER = "archives/audit-heads/"
HEADS_VERSION = 1
CHECK_LOCK = "daily audit chain check"
REWRITTEN = "the entry kept from an earlier day is gone or changed"


@dataclass(frozen=True)
class ChainHead:
    seq: int
    hash: str


async def check_audit_chains(db: AsyncSession, store: ListingStore, now: datetime) -> dict[str, str] | None:
    async with exclusive_job(db, CHECK_LOCK) as held:
        kept = await store.list_keys(HEADS_FOLDER) if held else []
        key = f"{HEADS_FOLDER}{now.date().isoformat()}.json"
        if not held or key in kept:
            return None
        earlier = _parsed(await store.get(kept[-1])) if kept else {}
        chains = await read_chains(db)
        problems = await _rewritten(db, earlier)
        problems |= {row["chain_name"]: row["problem"] for row in chains if row["problem"] is not None}
        _report(problems, checked=len(chains), now=now)
        await store.put(key, _stored(chains, problems, now), content_type="application/json")
        return problems


async def _rewritten(db: AsyncSession, earlier: Mapping[str, ChainHead]) -> dict[str, str]:
    return {chain: REWRITTEN for chain, head in earlier.items() if not await _still_there(db, chain, head)}


async def _still_there(db: AsyncSession, chain: str, head: ChainHead) -> bool:
    practice_id = practice_of_chain(chain)
    found = select(Activity.row_hash).where(Activity.chain_seq == head.seq)
    if practice_id is not None:
        found = select(AccessLog.row_hash).where(AccessLog.practice_id == practice_id, AccessLog.chain_seq == head.seq)
    current = await db.scalar(found)
    if current is not None:
        return current == head.hash
    return practice_id is not None and await _purged(db, chain, practice_id, head)


async def _purged(db: AsyncSession, chain: str, practice_id: str, head: ChainHead) -> bool:
    if await db.get(Practice, practice_id) is None:
        return True
    through = select(AuditChainAnchor.id).where(
        AuditChainAnchor.chain == chain, AuditChainAnchor.through_seq >= head.seq
    )
    return await db.scalar(through.limit(1)) is not None


def _report(problems: Mapping[str, str], *, checked: int, now: datetime) -> None:
    level = logging.ERROR if problems else logging.INFO
    details = {"checked_chains": checked, "broken": dict(problems)}
    log_counts(
        logger, "audit chains checked", {BROKEN_CHAINS_METRIC: len(problems)}, at=now, level=level, details=details
    )


def _stored(chains: Sequence[Mapping[str, Any]], problems: Mapping[str, str], now: datetime) -> bytes:
    heads = {row["chain_name"]: {"seq": row["head_seq"], "hash": row["head_hash"]} for row in chains if row["head_seq"]}
    body = {"version": HEADS_VERSION, "checked_at": now.isoformat(), "heads": heads, "problems": dict(problems)}
    return json.dumps(body, sort_keys=True).encode("utf-8")


def _parsed(data: bytes) -> dict[str, ChainHead]:
    body = json.loads(data)
    if body.get("version") != HEADS_VERSION:
        raise ValueError(f"audit heads of version {body.get('version')!r} cannot be read")
    return {chain: ChainHead(int(head["seq"]), str(head["hash"])) for chain, head in body["heads"].items()}
