from __future__ import annotations

from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

__all__ = ["matched_choice", "object_or", "valid_items", "valid_or"]

FLAG = TypeAdapter(bool)
TEXT = TypeAdapter(str)


def matched_choice(value: Any, options: tuple[str, ...]) -> Any:
    if isinstance(value, str):
        wanted = value.strip().lower()
        for option in options:
            if wanted == option.lower():
                return option
    return value


def valid_or[Kind](value: Any, kind: TypeAdapter[Kind], default: Kind) -> Kind:
    try:
        return kind.validate_python(value)
    except ValidationError:
        return default


def object_or(value: Any, default: Any) -> Any:
    return value if isinstance(value, dict | BaseModel) else default


def valid_items(value: Any, item: Any) -> list[Any]:
    if not isinstance(value, list):
        return []
    kind = TypeAdapter(item)
    return [found for entry in value if (found := valid_or(entry, kind, None)) is not None]
