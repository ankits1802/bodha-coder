import pytest

from app.services.finding import WITH_RAISE, Finding
from app.services.standing_choices import still_stands


def _diagnosis(action: str, after: str | None, default: str = "accept", **detail) -> Finding:
    return Finding(
        "diagnosis", "dx:I10", action, "Hypertension", "", "I10", after, default_choice=default, detail=detail
    )


def _procedure(before: str, after: str, **detail) -> Finding:
    return Finding("code_review", "cpt:99417", "replace", "Prolonged", "", before, after, detail=detail)


SEEN = _diagnosis("replace", "I12.9")


@pytest.mark.parametrize(
    "now",
    [
        _diagnosis("replace", "I13.0"),
        _diagnosis("remove", None),
        _diagnosis("replace", "I12.9", "keep"),
        _diagnosis("replace", "I12.9", units=2),
        _diagnosis("replace", "I12.9", **{WITH_RAISE: "99215"}),
    ],
)
def test_a_choice_ends_when_the_suggestion_proposes_something_else(now):
    assert still_stands(SEEN, SEEN) is True
    assert still_stands(SEEN, now) is False


def test_a_choice_stands_when_only_the_wording_and_the_quotes_change():
    reworded = Finding(
        "diagnosis", "dx:I10", "replace", "Hypertensive CKD", "New words", "I10", "I12.9", ("BP 150/92",)
    )
    assert still_stands(SEEN, reworded) is True


def test_a_modifier_on_the_visit_stands_when_the_visit_code_itself_changes():
    asked = {"on_visit": True, "modifier": "25"}
    assert still_stands(_procedure("99213", "99213", **asked), _procedure("99214", "99214", **asked)) is True


def test_a_choice_whose_suggestion_is_gone_from_its_reading_ends_only_for_code_changes():
    question = Finding("cdi", "cdiq-1", "ask", "Stage", "")
    assert still_stands(None, SEEN) is False
    assert still_stands(None, question) is True
