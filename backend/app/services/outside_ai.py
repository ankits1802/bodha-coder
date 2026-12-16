from __future__ import annotations

from app.ai.outside_ai import OutsideAiTool
from app.core.quotes import NoteQuotes
from app.services.finding import OUTSIDE_AI_SOURCE, Finding

__all__ = ["FINDING_KEY", "outside_ai_finding"]

FINDING_KEY = OUTSIDE_AI_SOURCE
SEVERITY = "High"
TITLE_TEXT = "Signs this note was drafted in an outside AI tool"
REASONING = (
    "A note drafted in a public AI tool may mean patient details were shared with a service that has no "
    "business associate agreement. Compliance may want to ask the provider how this note was written."
)


def outside_ai_finding(sign: OutsideAiTool, text: str | None, text_revision: int | None) -> Finding | None:
    if not sign.drafted or not text or not NoteQuotes(text).contains(sign.quote):
        return None
    return Finding(
        kind="audit_risk",
        key=FINDING_KEY,
        action="info",
        title=TITLE_TEXT,
        reasoning=REASONING,
        evidence=(sign.quote,),
        severity=SEVERITY,
        detail={"source": OUTSIDE_AI_SOURCE, "quote": sign.quote, "text_revision": text_revision},
        default_choice="keep",
    )
