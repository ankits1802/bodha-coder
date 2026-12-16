from datetime import timedelta

from sqlalchemy import select, update

from app.adapters.billing_contract import ChartPrice, ChartRead
from app.core.db import SessionFactory
from app.models import ChartUsage, Practice
from app.services.chart_usage import report_chart_reads
from tests.api.billing_helpers import LAST_PAID_DAY, TODAY_UTC, send_event, stripe_state
from tests.api.organization_helpers import combine, organization_of_two, stored_practice
from tests.builders import read_next_note, upload_note

COMPLETE = ChartPrice("complete", 50, standard=True)


async def _paying_group(harness):
    group = await organization_of_two(harness)
    await combine(harness, group, group.riverbend.id)
    state = stripe_state(None, organization_id=group.id, subscription_id="sub_org")
    assert (await send_event(harness, "evt_org", state)).status_code == 204
    return group


async def _read_one(harness, practice, icd_catalog) -> str:
    assert (await upload_note(harness, practice)).status_code == 200
    await read_next_note(harness, icd_catalog)
    return (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]


async def _usages() -> list[ChartUsage]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(ChartUsage).order_by(ChartUsage.read_at))).all())


async def _report(harness) -> int:
    async with SessionFactory() as db:
        return await report_chart_reads(db, harness.billing)


async def test_charts_read_after_leaving_combined_billing_are_billed_to_the_organization_for_its_period(
    harness, icd_catalog
):
    group = await _paying_group(harness)

    await combine(harness, group, group.riverbend.id, combined=False)
    note_id = await _read_one(harness, group.riverbend, icd_catalog)

    left = await stored_practice(group.riverbend.id)
    assert (left.combined_billing, left.renews_on, left.organization_pays_until) == (
        False,
        LAST_PAID_DAY,
        LAST_PAID_DAY,
    )
    [usage] = await _usages()
    assert (usage.practice_id, usage.note_id) == (group.riverbend.id, note_id)
    assert await _report(harness) == 1
    stripe = harness.billing["stripe"]
    assert stripe.covered == [("sub_org", COMPLETE)]
    assert stripe.reads == [ChartRead(f"chart-{note_id}", "cus_1", COMPLETE, usage.read_at)]


async def test_a_chart_read_while_combined_is_billed_to_the_organization_when_sent_after_leaving(harness, icd_catalog):
    group = await _paying_group(harness)
    note_id = await _read_one(harness, group.riverbend, icd_catalog)

    await combine(harness, group, group.riverbend.id, combined=False)

    [usage] = await _usages()
    assert await _report(harness) == 1
    assert harness.billing["stripe"].reads == [ChartRead(f"chart-{note_id}", "cus_1", COMPLETE, usage.read_at)]


async def test_once_the_organization_period_has_passed_a_practice_that_left_records_no_chart(harness, icd_catalog):
    group = await _paying_group(harness)
    await combine(harness, group, group.riverbend.id, combined=False)
    assert (await upload_note(harness, group.riverbend)).status_code == 200
    ended = TODAY_UTC - timedelta(days=2)
    async with SessionFactory() as db:
        await db.execute(
            update(Practice)
            .where(Practice.id == group.riverbend.id)
            .values(renews_on=ended, organization_pays_until=ended)
        )
        await db.commit()

    await read_next_note(harness, icd_catalog)

    assert await _usages() == []


async def test_a_practice_hq_takes_out_of_a_paying_organization_pays_on_its_own_from_that_day(harness):
    group = await _paying_group(harness)

    detached = await harness.client.delete(
        f"/api/hq/organizations/{group.id}/practices/{group.riverbend.id}", headers=group.hq
    )

    assert detached.status_code == 204, detached.text
    practice = await stored_practice(group.riverbend.id)
    assert (practice.organization_id, practice.combined_billing, practice.organization_pays_until) == (
        None,
        False,
        None,
    )
    view = (await harness.client.get("/api/plan", headers=group.riverbend.admin)).json()
    assert view["standing"] == "ended"
