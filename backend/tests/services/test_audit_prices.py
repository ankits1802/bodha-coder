from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.codes.billing_codes import Code
from app.services.audit_prices import em_prices, price_days
from app.services.estimates import claim_estimate

PLACE_OF_SETTING = {"facility": "31", "non_facility": "11"}


def test_visit_prices_start_each_year_and_on_the_2024_conversion_factor_change():
    assert price_days() == (
        date(2023, 1, 1),
        date(2024, 1, 1),
        date(2024, 3, 9),
        date(2025, 1, 1),
        date(2026, 1, 1),
        date(2027, 1, 1),
    )


def test_99306_and_99309_are_priced_from_their_2025_relative_values_and_a_consultation_is_not_priced():
    found = {(price.code, price.setting): price.amount for price in em_prices() if price.day == date(2025, 1, 1)}

    assert (found["99306", "non_facility"], found["99309", "non_facility"]) == (Decimal("175.32"), Decimal("104.16"))
    assert found["99306", "non_facility"] - found["99309", "non_facility"] == Decimal("71.16")
    assert ("99243", "non_facility") not in found


def test_every_visit_price_is_the_amount_the_claim_estimate_gives_that_code_on_that_day():
    for price in em_prices():
        estimate = claim_estimate((Code(price.code, "CPT"),), PLACE_OF_SETTING[price.setting], price.day)
        assert estimate is not None and estimate.unpriced == (), price
        assert estimate.total == price.amount, price
