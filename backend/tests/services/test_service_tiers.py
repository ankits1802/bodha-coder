import pytest

from app.core.errors import Conflict, Forbidden
from app.models import Practice
from app.models.service_tiers import PRACTICE_TIERS, RETIRED_TIERS, SERVICE_TIERS
from app.services.service_tiers import (
    OFFERED_TIERS,
    QUERIES_REFUSED,
    TIER_NOT_OFFERED,
    asks_providers,
    chart_rate_cents,
    check_tiers,
    checks_in_tier,
    entitled_checks,
    is_enterprise,
    refuse_out_of_tier,
    refuse_provider_query,
    refuse_unoffered_tier,
)

EVERY_CHECK = {"em": True, "icd": True, "cdi": True, "audit": True, "mips": True, "hcc": True}


def _practice(tier: str, *, rate: int | None = None, checks: dict[str, bool] | None = None) -> Practice:
    return Practice(name="Lakeside", service_tier=tier, chart_rate_cents=rate, checks=dict(checks or EVERY_CHECK))


def test_complete_holds_every_feature_and_coding_only_the_coding_checks():
    assert entitled_checks("coding") == {"em", "icd", "audit"}
    assert entitled_checks("complete") == {"em", "icd", "audit", "cdi", "mips", "hcc"}
    assert entitled_checks("queries") == frozenset()
    assert entitled_checks("gold") == frozenset()


def test_only_complete_is_offered_coding_is_kept_and_coding_and_feedback_is_retired():
    assert OFFERED_TIERS == ("complete",)
    assert PRACTICE_TIERS == ("coding", "complete")
    assert RETIRED_TIERS == ("queries",)
    assert SERVICE_TIERS == ("coding", "queries", "complete")


def test_a_tier_no_longer_offered_is_kept_only_by_a_practice_already_on_it():
    refuse_unoffered_tier(_practice("complete"), "complete")
    refuse_unoffered_tier(_practice("coding"), "complete")
    refuse_unoffered_tier(_practice("coding"), "coding")
    with pytest.raises(Conflict, match=TIER_NOT_OFFERED):
        refuse_unoffered_tier(_practice("complete"), "coding")
    with pytest.raises(Conflict, match=TIER_NOT_OFFERED):
        refuse_unoffered_tier(_practice("complete"), "queries")


def test_enterprise_is_complete_at_a_rate_hq_arranged():
    assert is_enterprise(_practice("complete", rate=30))
    assert not is_enterprise(_practice("complete"))
    assert not is_enterprise(_practice("coding", rate=15))


def test_every_check_names_the_lowest_tier_that_includes_it():
    assert check_tiers() == {
        "em": "coding",
        "icd": "coding",
        "cdi": "complete",
        "audit": "coding",
        "mips": "complete",
        "hcc": "complete",
    }


def test_the_checks_in_use_are_the_stored_ones_the_tier_includes():
    assert checks_in_tier(_practice("coding")) == {
        "em": True,
        "icd": True,
        "cdi": False,
        "audit": True,
        "mips": False,
        "hcc": False,
    }
    assert checks_in_tier(_practice("complete", checks={"em": True, "mips": True})) == {
        "em": True,
        "icd": True,
        "cdi": True,
        "audit": True,
        "mips": True,
        "hcc": False,
    }


def test_feedback_for_providers_comes_with_complete_and_not_with_coding():
    assert [asks_providers(_practice(tier)) for tier in ("coding", "complete")] == [False, True]
    with pytest.raises(Forbidden, match=QUERIES_REFUSED):
        refuse_provider_query(_practice("coding"))
    refuse_provider_query(_practice("complete"))


def test_a_check_outside_the_tier_is_refused_by_name_and_one_switched_off_is_not():
    with pytest.raises(Forbidden, match="the coding service tier does not include: cdi, mips"):
        refuse_out_of_tier(_practice("coding"), {**EVERY_CHECK, "hcc": False})
    refuse_out_of_tier(_practice("coding"), {**EVERY_CHECK, "cdi": False, "mips": False, "hcc": False})


def test_the_rate_is_the_tier_default_unless_hq_set_one():
    assert [chart_rate_cents(_practice(tier)) for tier in ("coding", "complete")] == [20, 50]
    assert chart_rate_cents(_practice("coding", rate=35)) == 35
    assert chart_rate_cents(_practice("complete", rate=0)) == 0
