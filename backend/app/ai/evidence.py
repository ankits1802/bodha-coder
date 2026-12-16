from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.ai.assessment_lines import with_assessment_lines
from app.ai.contracts import (
    DataEvidence,
    DiagnosisFinding,
    EmReview,
    MeatElement,
    MeatElements,
    MeatState,
    ModifierSuggestion,
    ProblemEvidence,
    RiskEvidence,
    UnverifiedQuote,
)
from app.core.passages import StatedTime, states_minutes
from app.core.quotes import NoteQuotes

__all__ = ["meat_states", "stated_time", "verified_diagnoses", "verified_em"]


def verified_em(em: EmReview, note_text: str | None) -> EmReview:
    quotes = NoteQuotes(note_text or "")
    dropped: list[UnverifiedQuote] = []
    problems = [kept for item in em.problems if (kept := _problem(item, quotes, dropped)) is not None]
    data = [kept for item in em.data if (kept := _data(item, quotes, dropped)) is not None]
    risk = [kept for item in em.risk if (kept := _risk(item, quotes, dropped)) is not None]
    minutes, time_quote = _time(em, quotes, dropped)
    principal = em.principal_physician_quote if quotes.contains(em.principal_physician_quote) else ""
    update = {
        "problems": with_assessment_lines(problems, note_text or ""),
        "modifiers": [_modifier(item, quotes) for item in em.modifiers],
        "data": data,
        "risk": risk,
        "time_minutes": minutes,
        "time_quote": time_quote,
        "principal_physician_quote": principal,
        "unverified": dropped,
    }
    return em.model_copy(update=update)


def verified_diagnoses(diagnoses: list[DiagnosisFinding], note_text: str | None) -> list[DiagnosisFinding]:
    quotes = NoteQuotes(note_text or "")
    return [_with_found_evidence(_with_checked_meat(diagnosis, quotes), quotes) for diagnosis in diagnoses]


def meat_states(elements: MeatElements) -> dict[str, dict[str, str]]:
    return {name: _stored_element(element) for name, element in elements.by_name().items()}


def stated_time(report: Mapping[str, Any] | None) -> StatedTime | None:
    em = (report or {}).get("em")
    if not isinstance(em, Mapping):
        return None
    minutes, quote = em.get("time_minutes"), em.get("time_quote")
    if isinstance(minutes, int) and isinstance(quote, str) and quote.strip():
        return StatedTime(quote, minutes)
    return None


def _problem(item: ProblemEvidence, quotes: NoteQuotes, dropped: list[UnverifiedQuote]) -> ProblemEvidence | None:
    if not quotes.contains(item.assessment_quote):
        dropped.append(
            UnverifiedQuote(element="problems", item=item.name, field="assessment_quote", quote=item.assessment_quote)
        )
        return None
    if item.plan_quote.strip() and not quotes.contains(item.plan_quote):
        dropped.append(UnverifiedQuote(element="problems", item=item.name, field="plan_quote", quote=item.plan_quote))
        return item.model_copy(update={"plan_quote": ""})
    return item


def _modifier(item: ModifierSuggestion, quotes: NoteQuotes) -> ModifierSuggestion:
    return item.model_copy(update={"found": [quote for quote in item.evidence if quotes.contains(quote)]})


def _data(item: DataEvidence, quotes: NoteQuotes, dropped: list[UnverifiedQuote]) -> DataEvidence | None:
    if not quotes.contains(item.quote):
        dropped.append(UnverifiedQuote(element="data", item=item.item, field="quote", quote=item.quote))
        return None
    if item.reason_quote.strip() and not quotes.contains(item.reason_quote):
        dropped.append(UnverifiedQuote(element="data", item=item.item, field="reason_quote", quote=item.reason_quote))
        return item.model_copy(update={"reason_quote": ""})
    return item


def _risk(item: RiskEvidence, quotes: NoteQuotes, dropped: list[UnverifiedQuote]) -> RiskEvidence | None:
    label = item.drug or item.kind
    if not quotes.contains(item.quote):
        dropped.append(UnverifiedQuote(element="risk", item=label, field="quote", quote=item.quote))
        return None
    if item.effect_quote.strip() and not quotes.contains(item.effect_quote):
        dropped.append(UnverifiedQuote(element="risk", item=label, field="effect_quote", quote=item.effect_quote))
        return item.model_copy(update={"effect_quote": ""})
    return item


def _time(em: EmReview, quotes: NoteQuotes, dropped: list[UnverifiedQuote]) -> tuple[int | None, str]:
    if em.time_minutes is None:
        return None, ""
    if states_minutes(em.time_quote, em.time_minutes) and quotes.contains(em.time_quote):
        return em.time_minutes, em.time_quote
    dropped.append(
        UnverifiedQuote(element="time", item=f"{em.time_minutes} minutes", field="time_quote", quote=em.time_quote)
    )
    return None, ""


def _with_found_evidence(diagnosis: DiagnosisFinding, quotes: NoteQuotes) -> DiagnosisFinding:
    return diagnosis.model_copy(update={"found": [quote for quote in diagnosis.evidence if quotes.contains(quote)]})


def _with_checked_meat(diagnosis: DiagnosisFinding, quotes: NoteQuotes) -> DiagnosisFinding:
    if diagnosis.meat_elements is None:
        return diagnosis
    checked = {name: _checked_element(element, quotes) for name, element in diagnosis.meat_elements.by_name().items()}
    return diagnosis.model_copy(update={"meat_elements": MeatElements(**checked)})


def _checked_element(element: MeatElement, quotes: NoteQuotes) -> MeatElement:
    if not element.present:
        return MeatElement(present=False, quote="", state="no")
    state: MeatState = "met" if quotes.contains(element.quote) else "not_found"
    return element.model_copy(update={"state": state})


def _stored_element(element: MeatElement) -> dict[str, str]:
    state: MeatState = element.state or ("not_found" if element.present else "no")
    return {"state": state, "quote": "" if state == "no" else element.quote}
