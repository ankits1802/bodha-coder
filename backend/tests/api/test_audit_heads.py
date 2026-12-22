from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, text

from app.core.db import SessionFactory
from app.models import AccessLog
from app.services.audit_heads import BROKEN_CHAINS_METRIC, HEADS_FOLDER, check_audit_chains
from tests.builders import maintenance, practice_with_provider
from tests.fakes import FakeListingStore

TODAY = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)
TOMORROW = TODAY + timedelta(days=1)
REWRITTEN = "the entry kept from an earlier day is gone or changed"


async def _check(store: FakeListingStore, now: datetime) -> dict[str, str] | None:
    async with SessionFactory() as db:
        return await check_audit_chains(db, store, now)


async def _last_entry(practice_id: str) -> AccessLog:
    async with SessionFactory() as db:
        query = select(AccessLog).where(AccessLog.practice_id == practice_id).order_by(AccessLog.chain_seq.desc())
        return (await db.scalars(query.limit(1))).one()


def _checks_logged(caplog) -> list[tuple[str, int]]:
    checks = [record for record in caplog.records if record.name == "bodha.audit"]
    return [(record.levelname, record.fields[BROKEN_CHAINS_METRIC]) for record in checks]


async def _practice_with_entries(harness):
    practice = await practice_with_provider(harness)
    assert (await harness.client.get("/api/access-log", headers=practice.admin)).status_code == 200
    return practice


async def test_the_heads_of_every_chain_are_kept_once_a_day(harness, caplog):
    practice = await _practice_with_entries(harness)
    store = FakeListingStore()

    with caplog.at_level("INFO", logger="bodha.audit"):
        assert await _check(store, TODAY) == {}
    assert await _check(store, TODAY + timedelta(hours=1)) is None

    assert list(store.objects) == [f"{HEADS_FOLDER}2026-12-22.json"]
    last = await _last_entry(practice.id)
    kept = json.loads(store.objects[f"{HEADS_FOLDER}2026-12-22.json"])
    assert kept["heads"][f"access_log:{practice.id}"] == {"seq": last.chain_seq, "hash": last.row_hash}
    assert _checks_logged(caplog) == [("INFO", 0)]


async def test_later_entries_leave_the_kept_heads_in_place(harness):
    practice = await _practice_with_entries(harness)
    store = FakeListingStore()
    await _check(store, TODAY)
    await harness.client.get("/api/access-log", headers=practice.admin)

    assert await _check(store, TOMORROW) == {}


async def test_an_entry_kept_earlier_and_now_gone_raises_the_alarm(harness, caplog):
    practice = await _practice_with_entries(harness)
    store = FakeListingStore()
    await _check(store, TODAY)
    last = await _last_entry(practice.id)
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(delete(AccessLog).where(AccessLog.id == last.id))
        await db.commit()

    async with SessionFactory() as db:
        problems = select(func.count()).select_from(text("bodha_verify_audit_log() WHERE problem IS NOT NULL"))
        assert await db.scalar(problems) == 0
    caplog.clear()
    with caplog.at_level("INFO", logger="bodha.audit"):
        assert await _check(store, TOMORROW) == {f"access_log:{practice.id}": REWRITTEN}

    assert _checks_logged(caplog) == [("ERROR", 1)]
