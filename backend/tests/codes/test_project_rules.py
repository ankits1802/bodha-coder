from dataclasses import dataclass

import pytest

from app.codes.documentation import measure_documentation
from app.codes.project_rules import (
    ALL_OF,
    BILLED_CODE_IN,
    EXAM_SYSTEMS_BELOW,
    EXAM_VITALS_ONLY,
    REQUIRED_ELEMENT_ABSENT,
    ROS_MINIMAL,
    ElementCheck,
    NoteFacts,
    RuleSpec,
    checked_params,
    element_check,
    hit_rule_ids,
    unchecked_rule_ids,
)


@dataclass(frozen=True)
class Measured:
    ros_minimal: bool
    exam_count: int | None
    vitals_only_systems: tuple[str, ...]


PHONE_LIKE = Measured(ros_minimal=True, exam_count=1, vitals_only_systems=("cardiovascular",))
THOROUGH = Measured(ros_minimal=False, exam_count=6, vitals_only_systems=())
ROS = RuleSpec("ros", ROS_MINIMAL, {})
FEW_SYSTEMS = RuleSpec("few", EXAM_SYSTEMS_BELOW, {"count": 3})
HEART_VITALS = RuleSpec("heart", EXAM_VITALS_ONLY, {"systems": ["cardiovascular"]})
HIGH_LEVELS = RuleSpec("high", BILLED_CODE_IN, {"codes": ["99309", "99310"]})
NO_SIGNATURE = RuleSpec("signature", REQUIRED_ELEMENT_ABSENT, {"element": "signature"})
PHONE_VISIT = RuleSpec("phone", ALL_OF, {"rule_ids": ["ros", "few", "high"]})
EVERY = {rule.id: rule for rule in (ROS, FEW_SYSTEMS, HEART_VITALS, HIGH_LEVELS, NO_SIGNATURE, PHONE_VISIT)}


def facts(documentation, billed=("99310", "I10"), absent=(), checked=None) -> NoteFacts:
    elements = ElementCheck(frozenset(absent if checked is None else checked), frozenset(absent))
    return NoteFacts(documentation, frozenset(billed), elements)


def test_a_short_ros_and_a_one_system_exam_billed_99310_hits_every_rule_of_the_phone_visit():
    hits = hit_rule_ids(list(EVERY.values()), facts(PHONE_LIKE, absent=("signature",)), EVERY)

    assert hits == ["ros", "few", "heart", "high", "signature", "phone"]


def test_a_thorough_note_billed_99213_hits_nothing():
    assert hit_rule_ids(list(EVERY.values()), facts(THOROUGH, billed=("99213",)), EVERY) == []


def test_a_combined_rule_needs_every_part_and_a_part_that_is_gone_fails_closed():
    billed_lower = facts(PHONE_LIKE, billed=("99308",))
    without_high = {key: rule for key, rule in EVERY.items() if key != "high"}

    assert hit_rule_ids([PHONE_VISIT], billed_lower, EVERY) == []
    assert hit_rule_ids([PHONE_VISIT], facts(PHONE_LIKE), without_high) == []


def test_a_note_without_readable_text_is_judged_only_on_its_codes_and_elements():
    unread = facts(None, absent=("signature",))

    assert hit_rule_ids(list(EVERY.values()), unread, EVERY) == ["high", "signature"]


def test_three_systems_are_not_below_three():
    three = Measured(ros_minimal=False, exam_count=3, vitals_only_systems=())

    assert hit_rule_ids([FEW_SYSTEMS], facts(three), EVERY) == []


def test_an_exam_bodha_did_not_find_is_never_below_a_count():
    unread = Measured(ros_minimal=False, exam_count=None, vitals_only_systems=())

    assert hit_rule_ids([FEW_SYSTEMS], facts(unread), EVERY) == []


def test_systems_whose_names_hold_a_slash_match_the_vitals_only_systems_as_stored():
    blood = RuleSpec("blood", EXAM_VITALS_ONLY, {"systems": ["hematologic/lymphatic", "allergic/immunologic"]})
    measured = Measured(ros_minimal=False, exam_count=4, vitals_only_systems=("hematologic/lymphatic",))

    assert hit_rule_ids([blood], facts(measured), {"blood": blood}) == ["blood"]


def test_the_rules_read_the_measures_of_a_note_whose_heme_lymph_exam_is_vital_signs_only():
    measured = measure_documentation("Physical exam:\nGeneral: alert.\nHeme/lymph: BP 120/80, HR 70\nAssessment: well.")
    blood = RuleSpec(
        "blood", EXAM_VITALS_ONLY, checked_params(EXAM_VITALS_ONLY, {"systems": ["hematologic/lymphatic"]})
    )
    rules = {rule.id: rule for rule in (blood, FEW_SYSTEMS, HEART_VITALS)}

    assert hit_rule_ids(list(rules.values()), facts(measured), rules) == ["blood", "few"]


def test_a_note_without_a_ros_or_an_exam_header_hits_no_documentation_rule():
    measured = measure_documentation("Chief complaint: refill.\nAssessment: hypertension.\nPlan: continue.")

    assert hit_rule_ids([ROS, FEW_SYSTEMS, HEART_VITALS], facts(measured), EVERY) == []


def test_a_deferred_exam_is_a_known_zero_and_below_any_count():
    measured = measure_documentation("Physical exam: deferred.\nAssessment: well.")

    assert hit_rule_ids([ROS, FEW_SYSTEMS], facts(measured), EVERY) == ["few"]


def test_a_combined_rule_reads_its_parts_whatever_their_status_and_only_the_judged_rules_can_hit():
    approved_alone = [PHONE_VISIT]

    assert hit_rule_ids(approved_alone, facts(PHONE_LIKE), EVERY) == ["phone"]


def test_a_combined_rule_does_not_take_another_combined_rule_as_a_part():
    nested = RuleSpec("nested", ALL_OF, {"rule_ids": ["phone", "ros"]})

    assert hit_rule_ids([nested], facts(PHONE_LIKE), {**EVERY, "nested": nested}) == []


def test_the_audit_rows_name_which_elements_were_checked_and_which_were_absent_by_name_or_head():
    rows = [
        {"element": "Practitioner signature with date", "present": False},
        {"element": "Follow-up plan", "present": True},
        {"element": "Plan (interventions, follow-up)", "present": False},
        {"element": "Advance care planning addressed", "present": False},
        {"element": "Vital signs"},
        "not a row",
    ]

    assert element_check(rows) == ElementCheck(
        checked=frozenset({"signature", "follow_up", "plan"}), absent=frozenset({"signature", "plan"})
    )


def test_an_element_rule_does_not_hit_a_note_whose_follow_up_plan_is_absent_and_its_plan_is_present():
    rows = [{"element": "Follow-up plan", "present": False}, {"element": "Plan with specific actions", "present": True}]
    plan = RuleSpec("plan", REQUIRED_ELEMENT_ABSENT, {"element": "plan"})
    found = element_check(rows)

    assert hit_rule_ids([plan], NoteFacts(THOROUGH, frozenset(), found), {"plan": plan}) == []


def test_an_element_the_audit_did_not_list_for_the_note_is_unchecked_and_so_is_a_combination_using_it():
    progress = element_check([{"element": "Plan (interventions, follow-up)", "present": True}])
    unsigned_high = RuleSpec("unsigned-high", ALL_OF, {"rule_ids": ["signature", "high"]})
    live = {**EVERY, "unsigned-high": unsigned_high}

    assert unchecked_rule_ids(list(live.values()), progress, live) == ["signature", "unsigned-high"]


@pytest.mark.parametrize(
    ("kind", "params", "expected"),
    [
        (ROS_MINIMAL, {}, {}),
        (EXAM_SYSTEMS_BELOW, {"count": 3}, {"count": 3}),
        (
            EXAM_VITALS_ONLY,
            {"systems": ["respiratory", "cardiovascular", "respiratory"]},
            {"systems": ["cardiovascular", "respiratory"]},
        ),
        (BILLED_CODE_IN, {"codes": ["99310", "99309"]}, {"codes": ["99309", "99310"]}),
        (REQUIRED_ELEMENT_ABSENT, {"element": "vital_signs"}, {"element": "vital_signs"}),
        (ALL_OF, {"rule_ids": ["a", "b", "a"]}, {"rule_ids": ["a", "b"]}),
    ],
)
def test_each_kind_takes_its_own_settings_in_a_fixed_order(kind, params, expected):
    assert checked_params(kind, params) == expected


@pytest.mark.parametrize(
    ("kind", "params", "message"),
    [
        ("call_length", {}, "is not a kind of project rule"),
        (ROS_MINIMAL, {"count": 2}, "takes no settings"),
        (EXAM_SYSTEMS_BELOW, {"count": 0}, "1 to 15"),
        (EXAM_SYSTEMS_BELOW, {"count": True}, "1 to 15"),
        (EXAM_VITALS_ONLY, {"systems": ["heart"]}, "not exam systems Bodha knows: heart"),
        (BILLED_CODE_IN, {"codes": ["I10"]}, "not billed CPT or HCPCS codes"),
        (REQUIRED_ELEMENT_ABSENT, {"element": "call length"}, "is not a required element"),
        (ALL_OF, {"rule_ids": ["a"]}, "choose 2 to 5"),
    ],
)
def test_settings_outside_the_catalogue_are_refused(kind, params, message):
    with pytest.raises(ValueError, match=message):
        checked_params(kind, params)
