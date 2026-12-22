from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any

from app.adapters.demo_answers import (
    DEMO_OUTCOMES,
    SCAN_TRANSCRIPT,
    BilledLine,
    DemoCodeBook,
    DemoOutcome,
    DemoRequest,
    demo_bundle,
)
from app.adapters.demo_documentation import with_documentation
from app.adapters.demo_note_boundaries import BOUNDARY_PARTS, demo_boundaries
from app.adapters.demo_rule_answers import RULE_CHECK_PARTS, with_rule_answers
from app.ai.contracts import ModelReply
from app.ai.errors import ModelRequestRejected
from app.ai.page_transcripts import marked_pages
from app.ai.prompts.context import ADDENDUM_HEADING_PATTERN, CONTEXT_HEADING
from app.core.config import DEMO_MODEL

__all__ = [
    "DEMO_MODEL",
    "DEMO_SIGNATURE_ANSWER",
    "DemoImageModel",
    "DemoModelClient",
    "demo_outcome",
    "demo_tokens",
    "read_request",
]

CHARACTERS_PER_TOKEN = 4
DEMO_SIGNATURE_ANSWER = {
    "is_signature": True,
    "contains_other_text": False,
    "multiple_signatures": False,
    "image_issues": [],
}
_NOTE = re.compile(r"<clinical_note>\n(?P<text>.*)\n</clinical_note>", re.S)


class DemoModelClient:
    def __init__(self, codes: DemoCodeBook) -> None:
        self._codes = codes

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        if schema is None:
            raise ModelRequestRejected("The demo model answers schema-bound review calls only.")
        parts = tuple(schema.get("properties", {}))
        if parts == BOUNDARY_PARTS:
            return _reply(prompt, json.dumps(demo_boundaries(prompt)))
        request = read_request(prompt, pdf)
        read = {} if parts == RULE_CHECK_PARTS else demo_bundle(parts, request, self._codes)
        bundle = with_documentation(read, request.note)
        return _reply(prompt, json.dumps(with_rule_answers(bundle, parts, prompt, request.note)))


class DemoImageModel:
    async def inspect_image(self, prompt: str, *, schema: dict[str, Any], image: bytes, mime_type: str) -> ModelReply:
        return ModelReply(text=json.dumps(DEMO_SIGNATURE_ANSWER), model=DEMO_MODEL, input_tokens=0, output_tokens=0)

    async def aclose(self) -> None:
        return None


def _reply(prompt: str, answer: str) -> ModelReply:
    return ModelReply(
        text=answer, model=DEMO_MODEL, input_tokens=demo_tokens(prompt), output_tokens=demo_tokens(answer)
    )


def demo_tokens(text: str) -> int:
    return max(1, len(text) // CHARACTERS_PER_TOKEN)


def demo_outcome(document: bytes) -> DemoOutcome:
    return DEMO_OUTCOMES[hashlib.sha256(document).digest()[0] % len(DEMO_OUTCOMES)]


def read_request(prompt: str, pdf: bytes | None) -> DemoRequest:
    context = _encounter(prompt)
    found = _NOTE.search(prompt)
    text = found["text"] if found else ""
    document, *addenda = ADDENDUM_HEADING_PATTERN.split(text, maxsplit=1)
    document = _without_scan_transcript(document)
    outcome: DemoOutcome = "matches" if addenda else demo_outcome(document.encode() if document.strip() else pdf or b"")
    billed = tuple(BilledLine(item["code"], item["type"]) for item in context["billedCodes"])
    scanned = marked_pages(prompt.replace(found[0], "") if found else prompt)
    return DemoRequest(outcome, text, billed, date.fromisoformat(context["dateOfService"]), scanned)


def _without_scan_transcript(text: str) -> str:
    return "\n".join("" if line.strip() == SCAN_TRANSCRIPT else line for line in text.split("\n")).strip()


def _encounter(prompt: str) -> dict[str, Any]:
    heading = prompt.find(CONTEXT_HEADING)
    start = prompt.find("{", heading) if heading >= 0 else -1
    if start < 0:
        raise ModelRequestRejected("The demo model found no encounter context in the prompt.")
    try:
        context, _ = json.JSONDecoder().raw_decode(prompt, start)
    except json.JSONDecodeError as error:
        raise ModelRequestRejected("The demo model could not read the encounter context.") from error
    return context
