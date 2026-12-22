import pytest

from app.codes.project_rules import (
    ALL_OF,
    BILLED_CODE_IN,
    CUSTOM,
    FLAGGED,
    MET,
    NOT_APPLICABLE,
    NOT_CHECKED,
    REQUIRED_ELEMENT_ABSENT,
    ElementCheck,
    NoteFacts,
    RuleSpec,
    checked_params,
    element_check,
    hit_rule_ids,
    rule_status,
    shown_status,
    unchecked_rule_ids,
)

ROS_QUESTION = "Is the review of systems missing or not documented system by system?"
EXAM_QUESTION = "Is the physical exam missing or not documented system by system?"
THIN_QUESTION = "Does the physical exam cover fewer than four body systems?"
ROS = RuleSpec("ros", CUSTOM, {"question": ROS_QUESTION, "codes": []})
EXAM = RuleSpec("exam", CUSTOM, {"question": EXAM_QUESTION, "codes": []})
THIN_99214 = RuleSpec("thin", CUSTOM, {"question": THIN_QUESTION, "codes": ["99214"]})
HIGH_LEVELS = RuleSpec("high", BILLED_CODE_IN, {"codes": ["99309", "99310"]})
NO_SIGNATURE = RuleSpec("signature", REQUIRED_ELEMENT_ABSENT, {"element": "signature"})
UNSIGNED_HIGH = RuleSpec("unsigned-high", ALL_OF, {"rule_ids": ["signature", "high"]})
EVERY = {rule.id: rule for rule in (ROS, EXAM, THIN_99214, HIGH_LEVELS, NO_SIGNATURE, UNSIGNED_HIGH)}


def facts(answers=None, billed=("99310", "I10"), absent=(), checked=None) -> NoteFacts:
    elements = ElementCheck(frozenset(absent if checked is None else checked), frozenset(absent))
    return NoteFacts(frozenset(billed), elements, answers or {})


def test_a_question_answered_yes_flags_the_note_and_one_answered_no_is_met():
    answered = facts({"ros": FLAGGED, "exam": MET})

    assert hit_rule_ids([ROS, EXAM], answered, EVERY) == ["ros"]
    assert [rule_status(rule, answered, EVERY) for rule in (ROS, EXAM)] == [FLAGGED, MET]


def test_a_question_without_an_answer_is_not_checked_and_never_met():
    unanswered = facts({"exam": "maybe"})

    assert hit_rule_ids([ROS, EXAM], unanswered, EVERY) == []
    assert unchecked_rule_ids([ROS, EXAM], unanswered, EVERY) == ["ros", "exam"]


def test_a_question_scoped_to_99214_does_not_apply_to_a_99310_visit_even_when_answered_yes():
    answered_yes = {"thin": FLAGGED}

    assert rule_status(THIN_99214, facts(answered_yes, billed=("99310",)), EVERY) == NOT_APPLICABLE
    assert rule_status(THIN_99214, facts(answered_yes, billed=("99214", "I10")), EVERY) == FLAGGED
    assert hit_rule_ids([THIN_99214], facts(answered_yes, billed=()), EVERY) == []


def test_a_question_in_scope_takes_the_model_answer_that_it_does_not_apply():
    assert rule_status(THIN_99214, facts({"thin": NOT_APPLICABLE}, billed=("99214",)), EVERY) == NOT_APPLICABLE
    assert rule_status(THIN_99214, facts({}, billed=("99214",)), EVERY) == NOT_CHECKED


def test_an_element_rule_flags_an_absent_element_and_is_not_checked_where_the_audit_did_not_list_it():
    progress = element_check([{"element": "Plan (interventions, follow-up)", "present": True}])
    unsigned = element_check([{"element": "Practitioner signature with date", "present": False}])
    signed = element_check([{"element": "Practitioner signature with date", "present": True}])

    statuses = [
        rule_status(NO_SIGNATURE, NoteFacts(frozenset(), found), EVERY) for found in (unsigned, signed, progress)
    ]

    assert statuses == [FLAGGED, MET, NOT_CHECKED]


def test_an_existing_combined_rule_flags_only_when_every_part_holds():
    assert hit_rule_ids([UNSIGNED_HIGH], facts(absent=("signature",)), EVERY) == ["unsigned-high"]
    assert hit_rule_ids([UNSIGNED_HIGH], facts(absent=("signature",), billed=("99308",)), EVERY) == []
    assert rule_status(UNSIGNED_HIGH, facts(checked=("signature",)), EVERY) == MET


def test_an_existing_combined_rule_is_not_checked_when_a_part_is_gone_nested_or_unread():
    without_high = {key: rule for key, rule in EVERY.items() if key != "high"}
    nested = RuleSpec("nested", ALL_OF, {"rule_ids": ["unsigned-high", "signature"]})
    unread = facts(billed=("99310",))

    assert rule_status(UNSIGNED_HIGH, facts(absent=("signature",)), without_high) == NOT_CHECKED
    assert rule_status(nested, facts(absent=("signature",)), {**EVERY, "nested": nested}) == NOT_CHECKED
    assert rule_status(UNSIGNED_HIGH, unread, EVERY) == NOT_CHECKED


def test_a_combined_rule_with_a_part_that_does_not_apply_does_not_apply():
    scoped = RuleSpec("scoped", ALL_OF, {"rule_ids": ["thin", "signature"]})

    assert rule_status(scoped, facts({"thin": FLAGGED}, absent=("signature",)), EVERY) == NOT_APPLICABLE


def test_a_note_shows_flagged_only_from_its_hit_row_and_not_checked_when_it_is_unread():
    answered_yes = facts({"ros": FLAGGED, "exam": MET})

    assert shown_status(ROS, answered_yes, EVERY, hit=True) == FLAGGED
    assert shown_status(ROS, answered_yes, EVERY, hit=False) == NOT_CHECKED
    assert shown_status(EXAM, answered_yes, EVERY, hit=False) == MET
    assert shown_status(EXAM, None, EVERY, hit=True) == NOT_CHECKED
    assert shown_status(THIN_99214, answered_yes, EVERY, hit=False) == NOT_APPLICABLE


@pytest.mark.parametrize(
    ("kind", "params", "expected"),
    [
        (CUSTOM, {"question": f"  {ROS_QUESTION}\n"}, {"question": ROS_QUESTION, "codes": []}),
        (
            CUSTOM,
            {"question": THIN_QUESTION, "codes": [" 99215", "99214", "99215", "g0438"]},
            {"question": THIN_QUESTION, "codes": ["99214", "99215", "G0438"]},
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
        ("ros_minimal", {}, "is not a kind of project rule"),
        ("exam_systems_below", {"count": 3}, "is not a kind of project rule"),
        (CUSTOM, {}, r"takes \['codes', 'question'\]"),
        (CUSTOM, {"question": "  "}, "1 to 300 characters"),
        (CUSTOM, {"question": "x" * 301}, "1 to 300 characters"),
        (CUSTOM, {"question": ROS_QUESTION, "codes": ["99214", "I10"]}, "not billed CPT or HCPCS codes: I10"),
        (CUSTOM, {"question": ROS_QUESTION, "codes": ["12345"]}, "not billed CPT or HCPCS codes: 12345"),
        (CUSTOM, {"question": ROS_QUESTION, "element": "plan"}, "takes"),
        (BILLED_CODE_IN, {"codes": []}, "choose 1 to 20"),
        (REQUIRED_ELEMENT_ABSENT, {"element": "call length"}, "is not a required element"),
        (ALL_OF, {"rule_ids": ["a"]}, "choose 2 to 5"),
    ],
)
def test_settings_outside_each_kind_are_refused(kind, params, message):
    with pytest.raises(ValueError, match=message):
        checked_params(kind, params)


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


def test_a_rule_may_name_a_code_medicare_lists_without_a_fee():
    params = checked_params(CUSTOM, {"question": ROS_QUESTION, "codes": ["11055", "G0127", "00142"]})
    assert params["codes"] == ["00142", "11055", "G0127"]
