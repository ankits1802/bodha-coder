from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.ai.bundle import bundle_schema
from app.ai.contracts import RiskEvidence
from app.ai.parts import PART_ORDER

NAME_MAPS = ("properties", "$defs")
DRUG_DECISION_FORMAT = {
    "anyOf": [{"type": "string", "enum": ["start", "stop", "change", "continue"]}, {"type": "null"}],
    "title": "Decision",
}


def _schemas(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for key in NAME_MAPS:
        for named in node.get(key, {}).values():
            yield from _schemas(named)
    if isinstance(node.get("items"), dict):
        yield from _schemas(node["items"])
    for branch in node.get("anyOf", []):
        yield from _schemas(branch)


def _every_schema() -> list[dict[str, Any]]:
    return list(_schemas(bundle_schema(PART_ORDER)))


def test_every_enum_value_in_the_answer_format_is_a_non_empty_string() -> None:
    values = [value for schema in _every_schema() for value in schema.get("enum", [])]

    assert {"start", "stop", "change", "continue", "MDM", "Time"} <= set(values)
    assert [value for value in values if not isinstance(value, str) or not value] == []


def test_every_property_name_in_the_answer_format_is_a_non_empty_string() -> None:
    names = [name for schema in _every_schema() for name in schema.get("properties", {})]

    assert "decision" in names
    assert [name for name in names if not name.strip()] == []


def test_a_drug_decision_is_one_of_four_words_or_null_in_the_answer_format() -> None:
    risk = bundle_schema(["em"])["$defs"]["RiskEvidence"]

    assert risk["properties"]["decision"] == DRUG_DECISION_FORMAT
    assert "decision" not in risk.get("required", [])


@pytest.mark.parametrize("answer", [{"decision": None}, {}, {"decision": ""}])
def test_a_risk_item_with_no_drug_decision_reads_as_no_decision(answer: dict[str, Any]) -> None:
    item = RiskEvidence.model_validate({"kind": "prescription_drug", **answer})

    assert item.decision == ""
