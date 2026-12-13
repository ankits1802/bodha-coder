from __future__ import annotations

__all__ = ["counted", "listed_range", "plural"]


def plural(count: int, noun: str, many: str | None = None) -> str:
    return noun if count == 1 else many or f"{noun}s"


def counted(count: int, noun: str, many: str | None = None) -> str:
    return f"{count:,} {plural(count, noun, many)}"


def listed_range(count: int, offset: int, noun: str, many: str | None = None) -> str:
    if count == 0:
        return f"no {plural(0, noun, many)}"
    if count == 1:
        return f"{noun} {offset + 1:,}"
    return f"{plural(count, noun, many)} {offset + 1:,} to {offset + count:,}"
