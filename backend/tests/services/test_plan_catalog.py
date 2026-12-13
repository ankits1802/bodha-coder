from datetime import date

import pytest

from app.adapters.billing_contract import ChartPrice
from app.core.errors import Invalid
from app.models import Practice
from app.services.plans import CATALOG, PLAN_KEYS, plan_terms, plan_with_seats, renewal_words
from app.services.service_tiers import chart_price, tier_catalog


def test_the_catalog_holds_a_trial_a_plan_paid_per_chart_and_enterprise():
    assert PLAN_KEYS == ("trial", "per_chart", "enterprise")
    assert [plan_terms(key).pricing for key in PLAN_KEYS] == ["free", "per_chart", "custom"]


@pytest.mark.parametrize(
    ("key", "users", "providers"),
    [("trial", 5, 2), ("per_chart", None, None), ("enterprise", None, None)],
)
def test_only_the_trial_limits_users_and_providers(key, users, providers):
    terms = plan_terms(key)
    assert (terms.max_users, terms.max_providers) == (users, providers)


@pytest.mark.parametrize("key", ["essentials", "professional", "basic"])
def test_a_plan_no_longer_sold_or_never_sold_is_refused(key):
    with pytest.raises(Invalid, match=key):
        plan_terms(key)


def test_the_catalog_cannot_be_changed_at_run_time():
    with pytest.raises(TypeError):
        CATALOG["free"] = CATALOG["trial"]


def test_the_catalog_offers_only_complete_at_fifty_cents_with_every_feature():
    assert tier_catalog() == [
        {
            "tier": "complete",
            "rate_cents": 50,
            "checks": ["audit", "cdi", "em", "hcc", "icd", "mips"],
            "asks_providers": True,
        }
    ]


def test_a_chart_is_priced_at_the_tier_rate_unless_hq_arranged_a_rate_for_that_tier():
    standard = Practice(service_tier="complete", chart_rate_cents=None)
    enterprise = Practice(service_tier="complete", chart_rate_cents=30)
    kept = Practice(service_tier="coding", chart_rate_cents=None)
    same_as_listed = Practice(service_tier="coding", chart_rate_cents=20)
    assert chart_price(standard) == ChartPrice("complete", 50, standard=True)
    assert chart_price(enterprise) == ChartPrice("complete", 30, standard=False)
    assert chart_price(kept) == ChartPrice("coding", 20, standard=True)
    assert chart_price(kept, "complete") == ChartPrice("complete", 50, standard=True)
    assert chart_price(same_as_listed) == ChartPrice("coding", 20, standard=True)


def test_activity_names_a_plan_and_its_seats_and_renewal_in_words():
    assert plan_with_seats("per_chart", 1) == "Per chart, 1 seat"
    assert plan_with_seats("trial", 10) == "Trial, 10 seats"
    assert renewal_words("enterprise", date(2099, 6, 30)) == "Enterprise, renews 30 Jun 2099"
    assert renewal_words("per_chart", None) == "Per chart, no end date"
