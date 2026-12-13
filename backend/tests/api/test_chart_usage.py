import logging

from sqlalchemy import select, update

from app.adapters.billing_contract import ChartPrice, ChartRead
from app.core.db import SessionFactory, exclusive_job
from app.models import ChartUsage, ChartUsageSend
from app.services.chart_usage import (
    MAX_FAILED_SENDS,
    NOT_PAYING,
    REPORT_LOCK,
    RETIRED_RATE,
    RUN_REPORTED,
    UNANSWERED,
    report_chart_reads,
    usage_identifier,
)
from tests.api.billing_helpers import send_event, stripe_state
from tests.builders import maintenance, practice_with_provider, read_next_note, sign_in, upload_note
from tests.fakes import NOTE_TEXT
from tests.timing import promptly

COMPLETE = ChartPrice("complete", 50, standard=True)
OLD_COMPLETE = ChartPrice("complete", 75, standard=True)
ARRANGED = ChartPrice("complete", 30, standard=False)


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


async def _report(harness, *, batch: int = 200) -> int:
    async with SessionFactory() as db:
        return await report_chart_reads(db, harness.billing, batch=batch)


def _run_lines(caplog) -> list[tuple[int, dict[str, int]]]:
    return [(record.levelno, record.fields) for record in caplog.records if record.getMessage() == RUN_REPORTED]


async def _arrange_rate(harness, practice, cents: int) -> None:
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    arranged = await harness.client.put(
        f"/api/hq/practices/{practice.id}/service-tier", headers=hq, json={"tier": "complete", "rate_cents": cents}
    )
    assert arranged.status_code == 204, arranged.text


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
    assert (usage.note_id, usage.tier, usage.rate_cents, usage.standard_rate) == (note_id, "complete", 50, True)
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


async def test_an_enterprise_rate_arranged_by_hq_is_kept_with_the_chart_and_sent_at_that_price(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _arrange_rate(harness, practice, ARRANGED.rate_cents)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)

    assert await _report(harness) == 1

    [usage] = await _usages()
    assert (usage.tier, usage.rate_cents, usage.standard_rate) == ("complete", 30, False)
    assert harness.billing["stripe"].covered == [("sub_1", ARRANGED)]
    assert harness.billing["stripe"].reads[0].price == ARRANGED


async def test_a_chart_whose_price_is_not_ready_waits_without_counting_toward_giving_up(harness, icd_catalog, caplog):
    caplog.set_level(logging.INFO, logger="bodha.billing")
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    stripe = harness.billing["stripe"]
    stripe.not_ready = {COMPLETE}

    for _ in range(MAX_FAILED_SENDS + 2):
        assert await _report(harness) == 0

    assert await _sends() == []
    waiting = {"sent": 0, "failed": 0, "skipped": 0, "waiting": 1, "unsent": 1}
    assert _run_lines(caplog) == [(logging.WARNING, waiting)] * (MAX_FAILED_SENDS + 2)
    stripe.not_ready = set()
    assert await _report(harness) == 1
    assert await _sends() == [("sent", None)]
    assert _run_lines(caplog)[-1] == (logging.INFO, {"sent": 1, "failed": 0, "skipped": 0, "waiting": 0, "unsent": 0})


async def test_a_chart_at_a_listed_rate_since_replaced_counts_each_refusal_and_is_given_up(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(ChartUsage).values(rate_cents=OLD_COMPLETE.rate_cents))
        await db.commit()
    harness.billing["stripe"].not_ready = {OLD_COMPLETE}

    for _ in range(MAX_FAILED_SENDS + 1):
        assert await _report(harness) == 0

    assert await _sends() == [("failed", RETIRED_RATE)] * MAX_FAILED_SENDS
    assert harness.billing["stripe"].reads == []


async def test_charts_waiting_for_a_price_never_hold_up_the_charts_read_after_them(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    await _arrange_rate(harness, practice, ARRANGED.rate_cents)
    sent = await upload_note(harness, practice, file_name="second.pdf", body=f"{NOTE_TEXT} Seen again.")
    assert sent.status_code == 200, sent.text
    await read_next_note(harness, icd_catalog)
    stripe = harness.billing["stripe"]
    stripe.not_ready = {COMPLETE}

    assert await _report(harness, batch=1) == 1

    assert [read.price for read in stripe.reads] == [ARRANGED]
    assert await _sends() == [("sent", None)]
    assert [usage.rate_cents for usage in await _usages()] == [COMPLETE.rate_cents, ARRANGED.rate_cents]


async def test_charts_are_sent_by_one_worker_at_a_time_and_each_only_once(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    await _read_one(harness, practice, icd_catalog)
    stripe = harness.billing["stripe"]

    async with SessionFactory() as holder, exclusive_job(holder, REPORT_LOCK) as held:
        assert held
        assert await promptly(_report(harness)) == 0
        assert (stripe.reads, await _sends()) == ([], [])

    assert await _report(harness) == 1
    assert await _report(harness) == 0
    assert len(stripe.reads) == 1
    assert await _sends() == [("sent", None)]
