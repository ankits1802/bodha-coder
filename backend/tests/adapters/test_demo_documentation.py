from __future__ import annotations

from app.adapters.demo_documentation import demo_documentation, with_documentation
from app.ai.audit import Examination, ReviewOfSystems

SYSTEM_BY_SYSTEM = (
    "Chief complaint: cough.\n"
    "Review of systems:\n"
    "Constitutional: no fever.\n"
    "Respiratory: cough.\n"
    "\n"
    "Physical exam:\n"
    "General: alert.\n"
    "Lungs: clear.\n"
    "Heart: regular rhythm.\n"
)


def test_the_demo_names_the_systems_of_a_note_written_system_by_system():
    found = demo_documentation(SYSTEM_BY_SYSTEM)

    assert found == {
        "reviewOfSystems": {"systems": ["constitutional", "respiratory"], "bySystem": True, "minimal": False},
        "examination": {
            "systems": ["constitutional", "cardiovascular", "respiratory"],
            "bySystem": True,
            "vitalsOnly": False,
        },
    }
    assert ReviewOfSystems.model_validate(found["reviewOfSystems"]).systems == ["constitutional", "respiratory"]
    assert Examination.model_validate(found["examination"]).bySystem is True


def test_the_demo_calls_a_one_line_review_minimal_and_an_exam_of_vitals_vitals_only():
    found = demo_documentation("ROS: negative.\nExam: BP 130/80, HR 72.\nPlan: rest.")

    assert found["reviewOfSystems"] == {"systems": [], "bySystem": False, "minimal": True}
    assert found["examination"] == {"systems": [], "bySystem": False, "vitalsOnly": True}


def test_the_demo_leaves_out_what_the_note_does_not_have_and_answers_only_an_audit():
    assert demo_documentation("Assessment: well.") == {"reviewOfSystems": None, "examination": None}
    assert with_documentation({"em": {}}, SYSTEM_BY_SYSTEM) == {"em": {}}
    assert with_documentation({"audit": {}}, SYSTEM_BY_SYSTEM)["audit"] == demo_documentation(SYSTEM_BY_SYSTEM)


def test_a_section_ends_at_the_next_heading_that_names_no_organ_system_or_vital_sign():
    found = demo_documentation(
        "ROS: negative.\nExam: lungs clear.\nAssessment and plan:\n1. Bronchitis, heart failure ruled out.\n"
    )
    labelled = demo_documentation("Physical exam:\nBP: 120/80\nLungs: clear.\nPlan: rest.\nHeart: see cardiology.")

    assert found["reviewOfSystems"] == {"systems": [], "bySystem": False, "minimal": True}
    assert found["examination"] == {"systems": ["respiratory"], "bySystem": False, "vitalsOnly": False}
    assert labelled["examination"] == {"systems": ["respiratory"], "bySystem": False, "vitalsOnly": False}
