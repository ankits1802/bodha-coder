import pytest

from app.services.round_agreement import group_agreement


def test_a_group_counts_its_checked_samples_and_gives_the_wilson_interval():
    row = group_agreement("level_correct", 4, 27, 3)

    assert {key: row[key] for key in ("level_group", "rounds", "checked", "right", "not_right")} == {
        "level_group": "level_correct",
        "rounds": 4,
        "checked": 30,
        "right": 27,
        "not_right": 3,
    }
    agreement = row["agreement"]
    assert (agreement["successes"], agreement["trials"]) == (27, 30)
    assert agreement["value"] == pytest.approx(0.9)
    assert agreement["low"] == pytest.approx(0.743789, abs=1e-6)
    assert agreement["high"] == pytest.approx(0.9654, abs=1e-6)


def test_a_group_with_no_checked_sample_has_no_agreement():
    assert group_agreement("billed_lower", 1, 0, 0)["agreement"] == {
        "successes": 0,
        "trials": 0,
        "value": None,
        "low": None,
        "high": None,
    }
