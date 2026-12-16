from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.em import is_em_code
from app.codes.note_codes import WrittenCode, visit_codes
from app.models import Note
from app.services.file_reads import stated_answer
from app.services.finding import Finding
from app.services.upload_matching import stated_codes

__all__ = ["STATED_CODE_KEY", "stated_code_finding", "stated_code_findings"]

STATED_CODE_KEY = "note_code"


def stated_code_finding(written: Sequence[WrittenCode], billed: Sequence[Code]) -> Finding | None:
    billed_em = next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)
    if billed_em is None:
        return None
    found = visit_codes(written)
    stated = list(dict.fromkeys(item.code for item in found))
    if not stated or billed_em in stated:
        return None
    named = ", ".join(stated)
    quotes = tuple(dict.fromkeys(item.quote for item in found))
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
    answer = await stated_answer(db, note.practice_id, note.file_sha256)
    found = stated_code_finding(stated_codes(answer), billed)
    return [found] if found is not None else []
