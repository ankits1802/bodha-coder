from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity, BillingEvent, Subscription
from app.services.second_subscription import SECOND_CANCELED
from tests.api.billing_helpers import practice_on_plan, send_event, stripe_state
from tests.api.organization_helpers import combine, organization_of_two


async def _stored() -> list[tuple[str, str]]:
    async with SessionFactory() as db:
        return [(row.subscription_id, row.status) for row in await db.scalars(select(Subscription))]


async def _told() -> list[str]:
    async with SessionFactory() as db:
        return list(await db.scalars(select(Activity.detail).where(Activity.action == SECOND_CANCELED)))


async def test_a_second_live_subscription_is_canceled_once_and_the_first_goes_on(harness):
    practice = await practice_on_plan(harness, "trial")
    second = stripe_state(practice.id, subscription_id="sub_2")
    await send_event(harness, "evt_1", stripe_state(practice.id))

    assert (await send_event(harness, "evt_2", second)).status_code == 204
    canceled = harness.billing["stripe"].subscriptions["sub_2"]
    assert (await send_event(harness, "evt_3", canceled)).status_code == 204

    assert harness.billing["stripe"].ended_now == ["sub_2"]
    assert await _stored() == [("sub_1", "active")]
    assert await _told() == ["stripe sub_2; stripe sub_1 goes on"]


async def test_a_second_subscription_that_could_not_be_canceled_is_tried_again_with_the_same_event(harness):
    practice = await practice_on_plan(harness, "trial")
    second = stripe_state(practice.id, subscription_id="sub_2")
    await send_event(harness, "evt_1", stripe_state(practice.id))
    harness.billing["stripe"].unavailable = True

    assert (await send_event(harness, "evt_2", second)).status_code == 503

    async with SessionFactory() as db:
        assert list(await db.scalars(select(BillingEvent.event_id))) == ["evt_1"]
    harness.billing["stripe"].unavailable = False
    assert (await send_event(harness, "evt_2", second)).status_code == 204
    assert (harness.billing["stripe"].ended_now, await _stored()) == (["sub_2"], [("sub_1", "active")])


async def test_a_new_subscription_takes_over_when_the_payment_service_says_the_first_has_ended(harness):
    practice = await practice_on_plan(harness, "trial")
    await send_event(harness, "evt_1", stripe_state(practice.id))
    harness.billing["stripe"].subscriptions["sub_1"] = stripe_state(practice.id, status="canceled")

    await send_event(harness, "evt_2", stripe_state(practice.id, subscription_id="sub_2"))

    assert (harness.billing["stripe"].ended_now, await _stored()) == ([], [("sub_2", "active")])


async def test_an_organization_keeps_its_first_subscription_too(harness):
    group = await organization_of_two(harness)
    await combine(harness, group, group.riverbend.id)
    await send_event(harness, "evt_1", stripe_state(None, organization_id=group.id, subscription_id="sub_org"))

    await send_event(harness, "evt_2", stripe_state(None, organization_id=group.id, subscription_id="sub_two"))

    assert (harness.billing["stripe"].ended_now, await _stored()) == (["sub_two"], [("sub_org", "active")])
