from sqlalchemy import select

from app.adapters.billing_contract import ChartPrice, ChartRead
from app.core.db import SessionFactory
from app.models import ChartUsage, ChartUsageSend
from app.services.chart_usage import MAX_FAILED_SENDS, NOT_PAYING, UNANSWERED, report_chart_reads, usage_identifier
from tests.api.billing_helpers import send_event, stripe_state
from tests.builders import practice_with_provider, read_next_note, sign_in, upload_note

COMPLETE = ChartPrice("complete", 75, standard=True)


async def _read_one(harness, practice, icd_catalog) -> str:
    assert (await upload_note(harness, practice)).status_code == 200
    await read_next_note(harness, icd_catalog)
    return (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]


async def _usages() -> list[ChartUsage]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(ChartUsage).order_by(ChartUsage.read_at))).all())


async def _sends() -> list[tuple[str, str | None]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(ChartUsageSend).order_by(ChartUsageSend.created_at, ChartUsageSend.id))
        return [(row.outcome, row.detail) for row in rows.all()]


async def _report(harness) -> int:
    async with SessionFactory() as db:
        return await report_chart_reads(db, harness.billing)


async def test_a_paying_practice_records_each_chart_once_on_its_first_read_and_reports_it_once(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    note_id = await _read_one(harness, practice, icd_catalog)
    changed = await harness.client.put(
        f"/api/notes/{note_id}/visit-type", headers=practice.admin, json={"visit_type": "New patient"}
    )
    assert changed.status_code == 200, changed.text
    await read_next_note(harness, icd_catalog)

    [usage] = await _usages()
    assert (usage.note_id, usage.tier, usage.rate_cents, usage.standard_rate) == (note_id, "complete", 75, True)
    assert await _report(harness) == 1
    assert await _report(harness) == 0

    stripe = harness.billing["stripe"]
    assert stripe.covered == [("sub_1", COMPLETE)]
    assert stripe.reads == [ChartRead(f"chart-{note_id}", "cus_1", COMPLETE, usage.read_at)]
    assert usage_identifier(note_id) == f"chart-{note_id}"
    assert await _sends() == [("sent", None)]


async def test_a_practice_with_no_live_subscription_is_never_charged(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _read_one(harness, practice, icd_catalog)
    assert await _usages() == []
    assert await _report(harness) == 0
    assert harness.billing["stripe"].reads == []


async def test_a_chart_read_while_paying_is_skipped_when_the_subscription_has_ended_before_it_is_sent(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    await send_event(harness, "evt_2", stripe_state(practice.id, status="canceled"))

    assert await _report(harness) == 0

    assert await _sends() == [("skipped", NOT_PAYING)]
    assert await _report(harness) == 0
    assert harness.billing["stripe"].reads == []


async def test_a_send_that_fails_is_retried_until_it_lands_and_given_up_after_the_limit(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    stripe = harness.billing["stripe"]
    stripe.unavailable = True

    for _ in range(MAX_FAILED_SENDS):
        assert await _report(harness) == 0
    assert await _report(harness) == 0

    assert await _sends() == [("failed", UNANSWERED)] * MAX_FAILED_SENDS
    stripe.unavailable = False
    assert await _report(harness) == 0


async def test_a_failed_send_lands_on_the_next_run(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    harness.billing["stripe"].unavailable = True
    assert await _report(harness) == 0
    harness.billing["stripe"].unavailable = False

    assert await _report(harness) == 1

    assert await _sends() == [("failed", UNANSWERED), ("sent", None)]


async def test_a_rate_arranged_by_hq_is_kept_with_the_chart_and_sent_at_that_price(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    arranged = await harness.client.put(
        f"/api/hq/practices/{practice.id}/service-tier", headers=hq, json={"tier": "queries", "rate_cents": 40}
    )
    assert arranged.status_code == 204, arranged.text
    await send_event(harness, "evt_1", stripe_state(practice.id, chart_tiers=("queries",)))
    await _read_one(harness, practice, icd_catalog)

    assert await _report(harness) == 1

    custom = ChartPrice("queries", 40, standard=False)
    [usage] = await _usages()
    assert (usage.tier, usage.rate_cents, usage.standard_rate) == ("queries", 40, False)
    assert harness.billing["stripe"].covered == [("sub_1", custom)]
    assert harness.billing["stripe"].reads[0].price == custom
