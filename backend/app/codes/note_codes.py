from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.codes.billing_codes import MAX_MODIFIERS, Code
from app.codes.em import is_em_code
from app.codes.modifiers import VISIT_MODIFIERS

__all__ = ["WrittenCode", "visit_code_of", "visit_codes", "visit_modifiers"]


@dataclass(frozen=True)
class WrittenCode:
    code: str
    modifiers: tuple[str, ...]
    quote: str


def visit_modifiers(written: Iterable[str]) -> tuple[str, ...]:
    kept = (modifier.strip().upper() for modifier in written)
    return tuple(modifier for modifier in kept if modifier in VISIT_MODIFIERS)[:MAX_MODIFIERS]


def visit_codes(written: Iterable[WrittenCode]) -> tuple[WrittenCode, ...]:
    return tuple(item for item in written if is_em_code(item.code))


def visit_code_of(written: Sequence[WrittenCode]) -> Code | None:
    visits = visit_codes(written)
    if len({item.code for item in visits}) != 1:
        return None
    modifiers = {item.modifiers for item in visits if item.modifiers}
    return Code(visits[0].code, "CPT", modifiers.pop() if len(modifiers) == 1 else ())
