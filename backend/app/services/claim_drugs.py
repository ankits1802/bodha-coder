from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

__all__ = ["drugs_by_line", "stored_drug"]

MODIFIERS = "modifiers"
SMALLEST_QUANTITY = Decimal("0.001")


def stored_drug(line: str, *, ndc: str, quantity: str, unit: str) -> dict[str, Any]:
    code, *modifiers = line.split("-")
    return {"code": code, MODIFIERS: modifiers, "ndc": ndc, "quantity": quantity, "unit": unit}


def drugs_by_line(stored: Sequence[Mapping[str, Any]] | None, lines: Mapping[str, int]) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for drug in stored or ():
        if MODIFIERS in drug:
            line = "-".join((drug["code"], *drug[MODIFIERS]))
            found[line] = _on_line(drug, line, drug["quantity"])
        else:
            found |= _shared(drug, {line: units for line, units in lines.items() if line.split("-")[0] == drug["code"]})
    return {line: found[line] for line in lines if line in found}


def _shared(drug: Mapping[str, Any], lines: Mapping[str, int]) -> dict[str, dict[str, str]]:
    if len(lines) < 2:
        return {line: _on_line(drug, line, drug["quantity"]) for line in lines}
    whole, units = Decimal(drug["quantity"]), sum(lines.values())
    *first, last = lines
    shares = {line: (whole * lines[line] / units).quantize(SMALLEST_QUANTITY) for line in first}
    shares[last] = whole - sum(shares.values())
    if min(shares.values()) <= 0:
        return {}
    return {line: _on_line(drug, line, f"{share.normalize():f}") for line, share in shares.items()}


def _on_line(drug: Mapping[str, Any], line: str, quantity: str) -> dict[str, str]:
    return {"code": line, "ndc": drug["ndc"], "quantity": quantity, "unit": drug["unit"]}
