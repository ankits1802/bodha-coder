from __future__ import annotations

import re
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.em import is_em_code
from app.models import Note
from app.services.finding import Finding
from app.services.passage_index import document_text

__all__ = ["STATED_CODE_KEY", "stated_code_finding", "stated_code_findings"]

STATED_CODE_KEY = "note_code"
STATED_CODE = re.compile(
    r"\b(?:cpt|codes?|coded|e/?m|level|bill(?:ed|ing)?|charge[ds]?|visit|service)\b[^.\n]{0,30}?\b(9\d{4})\b", re.I
)


def stated_code_finding(text: str, billed: Sequence[Code]) -> Finding | None:
    billed_em = next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)
    if billed_em is None:
        return None
    found = [(match.group(1), match.group(0).strip()) for match in STATED_CODE.finditer(text)]
    stated = list(dict.fromkeys(code for code, _ in found if is_em_code(code)))
    if not stated or billed_em in stated:
        return None
    named = ", ".join(stated)
    quotes = tuple(dict.fromkeys(quote for code, quote in found if code in stated))
    return Finding(
        "code_review",
        STATED_CODE_KEY,
        "review",
        f"Note documents {named}; claim bills {billed_em}",
        f"The note documents {named}; the claim bills {billed_em}. Clarify which code the visit was.",
        None,
        None,
        quotes,
        None,
        {"stated": stated, "billed": billed_em, "why": None},
        "keep",
    )


async def stated_code_findings(db: AsyncSession, note: Note, billed: Sequence[Code]) -> list[Finding]:
    text = await document_text(db, note.id)
    found = stated_code_finding(text.text, billed) if text is not None else None
    return [found] if found is not None else []
