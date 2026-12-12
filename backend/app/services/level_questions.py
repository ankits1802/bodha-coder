from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.ai.cdi import with_undetermined_option
from app.codes.em import is_accept_only
from app.services.finding import VISIT_KIND, Finding
from app.services.level_card import gap_elements

__all__ = ["LEVEL_QUESTIONS", "LEVEL_QUESTION_PREFIX", "LEVEL_SUPPORT_KEY", "LevelQuestion", "level_questions"]

LEVEL_QUESTION_PREFIX = "level:"
LEVEL_SUPPORT_KEY = "level_support"
QUESTION_REASON = "The visit level rests on this part of the documentation, which the note does not show."
UPCODED = "lower"


@dataclass(frozen=True)
class LevelQuestion:
    text: str
    options: tuple[str, ...]


LEVEL_QUESTIONS: Mapping[str, LevelQuestion] = MappingProxyType(
    {
        "problems": LevelQuestion(
            "For each condition you addressed at this visit, please document whether it is acute or chronic, its "
            "current status and the plan you made for it.",
            (
                "Each condition is stable and its plan is unchanged",
                "A condition changed and its plan was adjusted",
                "No other condition was addressed at this visit",
            ),
        ),
        "data": LevelQuestion(
            "Please document any test results, outside records or other sources you reviewed or ordered for this "
            "visit, and any history you obtained from someone other than the patient.",
            (
                "Results or outside records were reviewed or ordered",
                "History was obtained from another person",
                "Nothing beyond what is already documented",
            ),
        ),
        "risk": LevelQuestion(
            "For each medication or treatment you managed at this visit, please document its name, the decision you "
            "made, any dose change and how the patient is responding to it.",
            (
                "Started, stopped or dose changed",
                "Continued after assessing the response",
                "No medication or treatment decision at this visit",
            ),
        ),
    }
)


def level_questions(visit: Finding) -> list[Finding]:
    if visit.kind != VISIT_KIND or visit.action != UPCODED or is_accept_only(visit.code_before, visit.code_after):
        return []
    gaps = visit.detail.get("gaps") or []
    return [_question(element, visit) for element in gap_elements(gaps) if element in LEVEL_QUESTIONS]


def _question(element: str, visit: Finding) -> Finding:
    question = LEVEL_QUESTIONS[element]
    rows = {row["element"]: row for row in visit.detail.get("levels") or []}
    context = tuple(rows.get(element, {}).get("quotes") or ())
    detail = {
        "options": with_undetermined_option(list(question.options)),
        "suggested_text": None,
        "billed_code": visit.code_before,
        "level_element": element,
    }
    key = f"{LEVEL_QUESTION_PREFIX}{element}"
    return Finding("cdi_query", key, "ask", question.text, QUESTION_REASON, None, None, context, None, detail, "ask")
