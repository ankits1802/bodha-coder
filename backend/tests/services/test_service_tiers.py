import pytest

from app.core.errors import Forbidden
from app.models import Practice
from app.services.service_tiers import (
    QUERIES_REFUSED,
    asks_providers,
    chart_rate_cents,
    check_tiers,
    checks_in_tier,
    entitled_checks,
    refuse_out_of_tier,
    refuse_provider_query,
)

EVERY_CHECK = {"em": True, "icd": True, "cdi": True, "audit": True, "mips": True, "hcc": True}


def _practice(tier: str, *, rate: int | None = None, checks: dict[str, bool] | None = None) -> Practice:
    return Practice(name="Lakeside", service_tier=tier, chart_rate_cents=rate, checks=dict(checks or EVERY_CHECK))


def test_each_tier_adds_to_the_one_below():
    assert entitled_checks("coding") == {"em", "icd", "audit"}
    assert entitled_checks("queries") == {"em", "icd", "audit", "cdi"}
    assert entitled_checks("complete") == {"em", "icd", "audit", "cdi", "mips", "hcc"}
    assert entitled_checks("gold") == frozenset()


def test_every_check_names_the_lowest_tier_that_includes_it():
    assert check_tiers() == {
        "em": "coding",
        "icd": "coding",
        "cdi": "queries",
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


def test_only_the_question_tiers_ask_providers():
    assert [asks_providers(_practice(tier)) for tier in ("coding", "queries", "complete")] == [False, True, True]
    with pytest.raises(Forbidden, match=QUERIES_REFUSED):
        refuse_provider_query(_practice("coding"))
    refuse_provider_query(_practice("queries"))


def test_a_check_outside_the_tier_is_refused_by_name_and_one_switched_off_is_not():
    with pytest.raises(Forbidden, match="the coding service tier does not include: cdi, mips"):
        refuse_out_of_tier(_practice("coding"), {**EVERY_CHECK, "hcc": False})
    refuse_out_of_tier(_practice("coding"), {**EVERY_CHECK, "cdi": False, "mips": False, "hcc": False})


def test_the_rate_is_the_tier_default_unless_hq_set_one():
    assert [chart_rate_cents(_practice(tier)) for tier in ("coding", "queries", "complete")] == [20, 50, 75]
    assert chart_rate_cents(_practice("coding", rate=35)) == 35
    assert chart_rate_cents(_practice("complete", rate=0)) == 0
