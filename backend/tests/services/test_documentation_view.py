from __future__ import annotations

from app.services.documentation_view import documentation_view


def test_no_view_without_an_audit_or_from_an_audit_read_before_the_model_judged_documentation():
    assert documentation_view(None) is None
    assert documentation_view({"auditSummary": "Good."}) is None


def test_the_view_carries_the_model_systems_and_counts_a_short_exam_as_minimal():
    view = documentation_view(
        {
            "reviewOfSystems": {"systems": ["respiratory"], "bySystem": False, "minimal": True},
            "examination": {"systems": ["constitutional", "cardiovascular"], "bySystem": True, "vitalsOnly": False},
        }
    )

    assert view == {
        "ros": {"systems": ["respiratory"], "count": 1, "minimal": True, "by_system": False},
        "exam": {
            "systems": ["constitutional", "cardiovascular"],
            "count": 2,
            "vitals_only": False,
            "minimal": True,
            "by_system": True,
        },
    }


def test_an_exam_of_vitals_alone_is_vitals_only_and_a_missing_review_is_null():
    view = documentation_view(
        {"reviewOfSystems": None, "examination": {"systems": [], "bySystem": False, "vitalsOnly": True}}
    )

    assert view == {
        "ros": None,
        "exam": {"systems": [], "count": 0, "vitals_only": True, "minimal": False, "by_system": False},
    }


def test_a_full_exam_is_not_minimal():
    systems = ["constitutional", "eyes", "cardiovascular", "respiratory"]
    view = documentation_view({"examination": {"systems": systems, "bySystem": True, "vitalsOnly": False}})

    assert view is not None and view["exam"]["minimal"] is False and view["ros"] is None
