from collections.abc import Iterator
from typing import Any

import pytest

from app.ai.bundle import _PART_TYPES, bundle_schema
from app.ai.file_fields import FieldLists, FileFieldsAnswer, FileText, file_fields_request
from app.ai.note_boundaries import boundaries_request
from app.ai.rule_drafts import draft_schema
from app.ai.rule_questions import RuleCheckAnswer
from app.ai.schema import gemini_schema
from app.ai.signature_check import SIGNATURE_CHECK_SCHEMA

SCHEMAS = {
    "review": bundle_schema(_PART_TYPES),
    "file fields": file_fields_request(FileText("Note.pdf", ("Visit note",)), FieldLists()).schema,
    "note boundaries": boundaries_request({1: "Visit note"}).schema,
    "rule draft": draft_schema(),
    "rule check": gemini_schema(RuleCheckAnswer),
    "signature check": SIGNATURE_CHECK_SCHEMA,
}


def _choices(node: Any) -> Iterator[list[Any]]:
    if isinstance(node, dict):
        if isinstance(node.get("enum"), list):
            yield node["enum"]
        for value in node.values():
            yield from _choices(value)
    elif isinstance(node, list):
        for value in node:
            yield from _choices(value)


@pytest.mark.parametrize("name", SCHEMAS)
def test_no_schema_offers_a_blank_choice_which_gemini_refuses(name):
    choices = list(_choices(SCHEMAS[name]))

    assert all(found and "" not in found for found in choices)


def test_the_file_read_offers_one_several_or_unsure_and_an_unanswered_read_stays_blank():
    notes = SCHEMAS["file fields"]["properties"]["notes"]

    assert notes["enum"] == ["one", "several", "unsure"]
    assert "default" not in notes
    assert FileFieldsAnswer.model_validate({}).notes == ""
