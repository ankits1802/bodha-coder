import pytest

from app.adapters.billing_contract import ChartPrice
from app.core.errors import Invalid
from app.models import Practice
from app.services.plans import CATALOG, PLAN_KEYS, plan_terms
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


def test_the_tiers_are_priced_per_chart_and_only_the_upper_two_ask_providers():
    assert [(tier["tier"], tier["rate_cents"], tier["asks_providers"]) for tier in tier_catalog()] == [
        ("coding", 20, False),
        ("queries", 50, True),
        ("complete", 75, True),
    ]


def test_a_chart_is_priced_at_the_tier_rate_unless_hq_arranged_a_rate_for_that_tier():
    standard = Practice(service_tier="queries", chart_rate_cents=None)
    arranged = Practice(service_tier="queries", chart_rate_cents=40)
    same_as_listed = Practice(service_tier="coding", chart_rate_cents=20)
    assert chart_price(standard) == ChartPrice("queries", 50, standard=True)
    assert chart_price(standard, "complete") == ChartPrice("complete", 75, standard=True)
    assert chart_price(arranged) == ChartPrice("queries", 40, standard=False)
    assert chart_price(arranged, "coding") == ChartPrice("coding", 20, standard=True)
    assert chart_price(same_as_listed) == ChartPrice("coding", 20, standard=True)
