import importlib.util
from pathlib import Path

import pytest

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
FOUR_SYSTEMS = "Does the physical exam cover fewer than four body systems?"
ONE_LINE_ROS = "Does the note have a review of systems that names one body system or none?"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0056", VERSIONS / "0056_rules_as_questions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = _migration()
Rule = MIGRATION.StoredRule


def test_0056_follows_0055():
    assert (MIGRATION.revision, MIGRATION.down_revision) == ("0056", "0055")


@pytest.mark.parametrize(
    ("kind", "params", "question"),
    [
        ("ros_minimal", {}, ONE_LINE_ROS),
        ("exam_systems_below", {"count": 4}, FOUR_SYSTEMS),
        ("exam_systems_below", {"count": 1}, "Does the physical exam cover no body system?"),
        ("exam_systems_below", {"count": 20}, "Does the physical exam cover fewer than 20 body systems?"),
        (
            "exam_vitals_only",
            {"systems": ["cardiovascular"]},
            "Does the physical exam of the cardiovascular system record only vital signs?",
        ),
        (
            "exam_vitals_only",
            {"systems": ["ent", "hematologic/lymphatic", "respiratory"]},
            "Does the physical exam of the ears, nose and throat, hematologic and lymphatic or respiratory system "
            "record only vital signs?",
        ),
    ],
)
def test_each_retired_kind_becomes_a_question_with_its_settings_in_words(kind, params, question):
    assert MIGRATION.retired_question(kind, params) == question


def test_two_questions_join_into_one_that_asks_both():
    assert MIGRATION.joined_questions([ONE_LINE_ROS, FOUR_SYSTEMS]) == (
        "Does the note have a review of systems that names one body system or none, "
        "and does the physical exam cover fewer than four body systems?"
    )


def test_a_thin_exam_on_99214_visits_becomes_one_question_scoped_to_99214_and_its_proposed_parts_are_removed():
    rules = [
        Rule("exam", "exam_systems_below", {"count": 4}, "proposed"),
        Rule("billed", "billed_code_in", {"codes": ["99214"]}, "proposed"),
        Rule("combined", "all_of", {"rule_ids": ["exam", "billed"]}, "approved"),
    ]

    found = MIGRATION.conversion(rules)

    assert found.questions == {
        "exam": {"question": FOUR_SYSTEMS, "codes": []},
        "combined": {"question": FOUR_SYSTEMS, "codes": ["99214"]},
    }
    assert (found.retired_parts, found.stale_hits) == (["exam", "billed"], ["exam", "combined", "billed"])


def test_parts_approved_on_their_own_stay_and_a_retired_one_becomes_its_own_question():
    rules = [
        Rule("ros", "ros_minimal", {}, "approved"),
        Rule("exam", "exam_systems_below", {"count": 4}, "proposed"),
        Rule("billed", "billed_code_in", {"codes": ["99310"]}, "approved"),
        Rule("combined", "all_of", {"rule_ids": ["ros", "exam", "billed"]}, "approved"),
    ]

    found = MIGRATION.conversion(rules)

    assert found.questions["ros"] == {"question": ONE_LINE_ROS, "codes": []}
    assert found.questions["combined"] == {
        "question": "Does the note have a review of systems that names one body system or none, "
        "and does the physical exam cover fewer than four body systems?",
        "codes": ["99310"],
    }
    assert found.retired_parts == ["exam"]


def test_a_combination_that_cannot_be_one_question_keeps_its_parts_and_forgets_its_hits():
    rules = [
        Rule("signature", "required_element_absent", {"element": "signature"}, "proposed"),
        Rule("exam", "exam_systems_below", {"count": 3}, "proposed"),
        Rule("billed", "billed_code_in", {"codes": ["99214"]}, "proposed"),
        Rule("other", "billed_code_in", {"codes": ["99215"]}, "proposed"),
        Rule("with-element", "all_of", {"rule_ids": ["signature", "exam"]}, "approved"),
        Rule("two-billed", "all_of", {"rule_ids": ["exam", "billed", "other"]}, "approved"),
        Rule("gone-part", "all_of", {"rule_ids": ["exam", "missing"]}, "approved"),
    ]

    found = MIGRATION.conversion(rules)

    assert list(found.questions) == ["exam"]
    assert found.retired_parts == []
    assert found.stale_hits == ["exam", "with-element", "two-billed", "gone-part"]


def test_a_part_still_read_by_a_combination_left_as_it_is_is_not_removed():
    rules = [
        Rule("exam", "exam_systems_below", {"count": 3}, "proposed"),
        Rule("billed", "billed_code_in", {"codes": ["99214"]}, "proposed"),
        Rule("thin-99214", "all_of", {"rule_ids": ["exam", "billed"]}, "approved"),
        Rule("signature", "required_element_absent", {"element": "signature"}, "proposed"),
        Rule("thin-unsigned", "all_of", {"rule_ids": ["signature", "exam"]}, "approved"),
        Rule("removed", "all_of", {"rule_ids": ["signature", "billed"]}, "removed"),
    ]

    found = MIGRATION.conversion(rules)

    assert found.retired_parts == ["billed"]
    assert found.stale_hits == ["exam", "thin-99214", "billed", "thin-unsigned"]


def test_rules_of_kinds_that_stay_are_left_alone():
    rules = [
        Rule("billed", "billed_code_in", {"codes": ["99214"]}, "approved"),
        Rule("signature", "required_element_absent", {"element": "signature"}, "approved"),
        Rule("combined", "all_of", {"rule_ids": ["billed", "signature"]}, "approved"),
        Rule("asked", "custom", {"question": FOUR_SYSTEMS, "codes": []}, "approved"),
    ]

    assert MIGRATION.conversion(rules) == MIGRATION.Conversion({}, [], [])


def test_a_closed_project_keeps_the_hits_of_the_rules_it_converts():
    rules = [
        Rule("exam", "exam_systems_below", {"count": 4}, "approved", closed=True),
        Rule("billed", "billed_code_in", {"codes": ["99214"]}, "proposed", closed=True),
        Rule("thin-99214", "all_of", {"rule_ids": ["exam", "billed"]}, "approved", closed=True),
        Rule("ros", "ros_minimal", {}, "approved"),
    ]

    found = MIGRATION.conversion(rules)

    assert found.questions == {
        "exam": {"question": FOUR_SYSTEMS, "codes": []},
        "ros": {"question": ONE_LINE_ROS, "codes": []},
        "thin-99214": {"question": FOUR_SYSTEMS, "codes": ["99214"]},
    }
    assert (found.retired_parts, found.stale_hits) == (["billed"], ["ros"])


def test_only_closed_projects_still_convert_with_no_hits_to_forget():
    rules = [Rule("ros", "ros_minimal", {}, "approved", closed=True)]

    assert MIGRATION.conversion(rules) == MIGRATION.Conversion({"ros": {"question": ONE_LINE_ROS, "codes": []}}, [], [])


def test_stored_rows_are_read_with_their_settings_and_whether_their_project_is_closed():
    rows = [
        ("r1", "exam_systems_below", '{"count": 4}', "approved", False),
        ("r2", "ros_minimal", "{}", "approved", True),
    ]

    assert MIGRATION.stored_rules(rows) == [
        Rule("r1", "exam_systems_below", {"count": 4}, "approved"),
        Rule("r2", "ros_minimal", {}, "approved", True),
    ]
