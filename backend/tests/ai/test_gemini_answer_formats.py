import json

import pytest
from google.genai import _transformers

from app.ai.bundle import _PART_TYPES, bundle_schema
from app.ai.rule_drafts import _schema, draft_request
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
