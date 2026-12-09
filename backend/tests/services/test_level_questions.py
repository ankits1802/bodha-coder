import re

import pytest

from app.services.finding import Finding
from app.services.level_questions import LEVEL_QUESTIONS, level_questions
from app.services.written_questions import written_question

LEADING_WORDS = re.compile(
    r"\b(99\d{3}|level|moderate|high|low|straightforward|upcod\w*|downcod\w*|billed?|code|payment|reimburs\w*|"
    r"\$|money|support)\b",
    re.IGNORECASE,
)


def _visit(action: str, elements: list[list[str]], billed: str = "99309", supported: str = "99308") -> Finding:
    gaps = [{"elements": combo, "needs": ["something"] * len(combo)} for combo in elements]
    levels = [{"element": "risk", "quotes": ["Continue metoprolol 25 mg twice daily."]}]
    return Finding("em", "em", action, "Visit", "", billed, supported, detail={"gaps": gaps, "levels": levels})


def test_an_upcoded_visit_asks_once_about_each_element_it_lacks_and_never_about_time():
    questions = level_questions(_visit("lower", [["problems", "risk"], ["data", "risk"], ["time"]]))
    assert [item.key for item in questions] == ["level:problems", "level:risk", "level:data"]
    assert {(item.kind, item.action, item.default_choice) for item in questions} == {("cdi_query", "ask", "ask")}
    assert questions[1].evidence == ("Continue metoprolol 25 mg twice daily.",)
    assert questions[1].detail["billed_code"] == "99309"


@pytest.mark.parametrize("action", ["keep", "raise", "review", "replace"])
def test_only_an_upcoded_visit_asks(action):
    assert level_questions(_visit(action, [["risk"]])) == []


def test_a_level_an_addendum_cannot_reach_asks_nothing_and_a_lower_step_of_the_same_visit_still_asks():
    assert level_questions(_visit("lower", [["problems", "risk"], ["data"]], "99310", "99309")) == []
    lowered_twice = level_questions(_visit("lower", [["problems", "risk"]], "99310", "99308"))
    assert [item.key for item in lowered_twice] == ["level:problems", "level:risk"]


@pytest.mark.parametrize("element", ["problems", "data", "risk"])
def test_each_question_is_neutral_and_offers_clinically_undetermined(element):
    question = LEVEL_QUESTIONS[element]
    asked = level_questions(_visit("lower", [[element]]))[0]
    assert asked.title == question.text
    written_question(question.text)
    assert LEADING_WORDS.search(question.text) is None
    assert all(LEADING_WORDS.search(option) is None for option in question.options)
    assert asked.detail["options"] == [*question.options, "Clinically undetermined"]
    assert len(question.options) == 3
