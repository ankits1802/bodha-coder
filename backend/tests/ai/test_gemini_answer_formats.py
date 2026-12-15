import json

import pytest
from google.genai import _transformers

from app.ai.bundle import _PART_TYPES, bundle_schema
from app.ai.rule_drafts import _schema
from app.ai.rule_requests import draft_request
from app.ai.schema import without_bounds
from app.ai.signature_check import SIGNATURE_CHECK_SCHEMA


class DeveloperApi:
    vertexai = False


FORMATS = {
    "rule draft without codes": _schema(draft_request("Look for notes where the ROS is one line.", None)),
    "rule draft with codes": _schema(draft_request("Flag 99310 visits. ROS one line.", ["99309"])),
    "note reading with every part": bundle_schema(list(_PART_TYPES)),
    "signature check": SIGNATURE_CHECK_SCHEMA,
}


@pytest.mark.parametrize("name", sorted(FORMATS))
def test_every_answer_format_bodha_sends_passes_the_google_library_before_any_call(name):
    _transformers.t_schema(DeveloperApi(), json.loads(json.dumps(FORMATS[name])))


def test_a_bound_google_cannot_read_is_refused_by_the_library_so_this_check_bites():
    refused = {"type": "object", "properties": {"part": {"type": "integer", "exclusiveMaximum": 20}}}
    with pytest.raises(ValueError):
        _transformers.t_schema(DeveloperApi(), refused)


BOUND_KEYS = {
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minItems",
    "maxItems",
    "minLength",
    "maxLength",
}


def bounds_in(node, *, in_name_map=False):
    if isinstance(node, dict):
        found = set() if in_name_map else BOUND_KEYS & set(node)
        for key, value in node.items():
            found |= bounds_in(value, in_name_map=not in_name_map and key in {"properties", "$defs"})
        return found
    if isinstance(node, list):
        return set().union(*(bounds_in(value) for value in node)) if node else set()
    return set()


@pytest.mark.parametrize("name", ["rule draft without codes", "rule draft with codes"])
def test_a_rule_draft_format_carries_no_bounds_because_gemini_refused_them_as_too_many_states_to_serve(name):
    assert bounds_in(FORMATS[name]) == set()


def test_bounds_are_dropped_but_a_property_named_like_a_bound_is_kept():
    schema = {
        "type": "object",
        "properties": {
            "maximum": {"type": "integer", "minimum": 1, "maximum": 9},
            "codes": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 5}},
        },
    }
    assert without_bounds(schema) == {
        "type": "object",
        "properties": {"maximum": {"type": "integer"}, "codes": {"type": "array", "items": {"type": "string"}}},
    }
