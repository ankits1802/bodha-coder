from __future__ import annotations

from app.ai.contracts import MeatElement, MeatElements


def met(quote: str) -> MeatElement:
    return MeatElement(present=True, quote=quote, state="met")


def verified_meat(assess: str, **others: str) -> MeatElements:
    return MeatElements(assess=met(assess), **{name: met(quote) for name, quote in others.items()})
