from __future__ import annotations

import re

from app.ai.contracts import DataEvidence, EmReview, ProblemEvidence, RiskEvidence, UnverifiedQuote
from app.core.quotes import NoteQuotes

__all__ = ["verified_em"]

_NUMBER = re.compile(r"\d+")


def verified_em(em: EmReview, note_text: str | None) -> EmReview:
    quotes = NoteQuotes(note_text or "")
    dropped: list[UnverifiedQuote] = []
    problems = [kept for item in em.problems if (kept := _problem(item, quotes, dropped)) is not None]
    data = [kept for item in em.data if (kept := _data(item, quotes, dropped)) is not None]
    risk = [kept for item in em.risk if (kept := _risk(item, quotes, dropped)) is not None]
    minutes, time_quote = _time(em, quotes, dropped)
    update = {
        "problems": problems,
        "data": data,
        "risk": risk,
        "time_minutes": minutes,
        "time_quote": time_quote,
        "unverified": dropped,
    }
    return em.model_copy(update=update)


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
    stated = str(em.time_minutes) in _NUMBER.findall(em.time_quote)
    if stated and quotes.contains(em.time_quote):
        return em.time_minutes, em.time_quote
    dropped.append(
        UnverifiedQuote(element="time", item=f"{em.time_minutes} minutes", field="time_quote", quote=em.time_quote)
    )
    return None, ""
