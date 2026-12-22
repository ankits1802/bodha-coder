from __future__ import annotations

from datetime import date

import pytest

from app.codes.cms_codes import code_standing
from app.codes.specialties import SPECIALTIES
from app.codes.specialty_presets import DATA_DIR, NATIONAL, load_preset, offered_preset

TODAY = date(2026, 12, 22)
NEXT_YEAR = date(2027, 1, 1)
KEYS = [specialty.key for specialty in SPECIALTIES]


def test_every_specialty_has_one_preset_file_and_no_file_is_left_over():
    assert sorted(path.stem for path in DATA_DIR.glob("*.json")) == sorted(KEYS)


@pytest.mark.parametrize("key", KEYS)
def test_a_preset_lists_codes_that_stand_and_rules_the_service_accepts(key):
    preset = load_preset(key)

    assert preset.codes
    assert [item.code for item in preset.codes if not code_standing(item.code, TODAY).confirmed] == []
    assert all(item.label and item.group for item in preset.codes)
    assert all(rule.source for rule in preset.rules)


@pytest.mark.parametrize("key", KEYS)
def test_only_rules_read_in_a_national_source_are_offered(key):
    offered = offered_preset(key, TODAY)

    assert all(rule.scope == NATIONAL and rule.read_on and rule.url for rule in offered.rules)


def test_a_code_that_ends_leaves_the_preset_on_that_day():
    before = {item.code for item in offered_preset("urology", TODAY).codes}
    after = {item.code for item in offered_preset("urology", NEXT_YEAR).codes}

    assert before - after == {"55712", "55713"}
    assert not any({"55712", "55713"} & set(rule.codes) for rule in offered_preset("urology", NEXT_YEAR).rules)


def test_a_rule_keeps_the_codes_that_stand_and_goes_when_none_is_left():
    before = {rule.id: rule for rule in offered_preset("sleep-medicine", TODAY).rules}
    after = {rule.id: rule for rule in offered_preset("sleep-medicine", NEXT_YEAR).rules}

    assert set(after) <= set(before)
    assert all(rule.codes for rule_id, rule in after.items() if before[rule_id].codes)
    assert all(code_standing(code, NEXT_YEAR).confirmed for rule in after.values() for code in rule.codes)


def test_an_unknown_specialty_has_no_preset():
    with pytest.raises(KeyError):
        load_preset("astrology")
