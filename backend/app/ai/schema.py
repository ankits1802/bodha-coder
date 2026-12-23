from __future__ import annotations

from typing import Any

from pydantic import BaseModel

__all__ = ["gemini_schema", "without_bounds"]

_SCHEMA_NAME_MAPS = frozenset({"properties", "$defs", "definitions"})
_ADDITIONAL = frozenset({"additionalProperties"})
_BOUNDS = frozenset(
    {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems", "minLength", "maxLength"}
)


def gemini_schema(model: type[BaseModel]) -> dict[str, Any]:
    return _without_blank_choices(_without(model.model_json_schema(), _ADDITIONAL))


def without_bounds(schema: dict[str, Any]) -> dict[str, Any]:
    return _without(schema, _BOUNDS)


def _without_blank_choices(node: Any) -> Any:
    if isinstance(node, list):
        return [_without_blank_choices(value) for value in node]
    if not isinstance(node, dict):
        return node
    kept = {key: _without_blank_choices(value) for key, value in node.items()}
    if isinstance(node.get("enum"), list) and "" in node["enum"]:
        kept["enum"] = [value for value in node["enum"] if value != ""]
        if node.get("default") == "":
            del kept["default"]
    return kept


def _without(node: Any, keys: frozenset[str], *, in_name_map: bool = False) -> Any:
    if isinstance(node, dict):
        return {
            key: _without(value, keys, in_name_map=not in_name_map and key in _SCHEMA_NAME_MAPS)
            for key, value in node.items()
            if in_name_map or key not in keys
        }
    if isinstance(node, list):
        return [_without(value, keys) for value in node]
    return node
