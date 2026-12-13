from __future__ import annotations

import pytest

from tests.builders import practice_with_provider

VISIT_LEVELS = "/api/insights/visit-levels"


@pytest.mark.parametrize(("period", "value"), [("month", "9999-12"), ("quarter", "9999-Q4"), ("month", "2026-13")])
async def test_a_period_past_the_calendar_or_not_a_period_is_refused_as_invalid(harness, period, value):
    practice = await practice_with_provider(harness)

    refused = await harness.client.get(VISIT_LEVELS, headers=practice.admin, params={"period": period, "value": value})

    assert refused.status_code == 422, refused.text


async def test_the_last_month_the_calendar_can_end_is_shown(harness):
    practice = await practice_with_provider(harness)

    shown = await harness.client.get(
        VISIT_LEVELS, headers=practice.admin, params={"period": "month", "value": "9999-11"}
    )

    assert (shown.status_code, shown.json()["value"]) == (200, "9999-11")
