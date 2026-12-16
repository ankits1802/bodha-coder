from __future__ import annotations

import json
import re
from typing import Any

__all__ = ["extract_json", "parse_json_loose", "render_json_template"]

_WRAPPING_FENCE = re.compile(r"\A```(?:json)?[ \t]*\n?(?P<body>[\s\S]*?)\s*```\Z", re.IGNORECASE)
_TEMPLATE_SLOT = "{{json .}}"


def extract_json(text: str) -> str:
    text = text.strip()
    wrapped = _WRAPPING_FENCE.match(text)
    if wrapped:
        return wrapped.group("body").strip()
    if _parses(text):
        return text
    array_start, object_start = text.find("["), text.find("{")
    if array_start != -1 and (object_start == -1 or array_start < object_start):
        array_end = text.rfind("]")
        if array_end > array_start:
            return text[array_start : array_end + 1].strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        extracted = text[start : end + 1].strip()
        if '"' in extracted and ":" in extracted:
            return extracted
    return text


def parse_json_loose(text: str) -> Any:
    try:
        return json.loads(extract_json(text))
    except (ValueError, TypeError):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _parses(text: str) -> bool:
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def render_json_template(template: str, data: Any) -> str:
    return template.replace(_TEMPLATE_SLOT, json.dumps(data, indent=2))
