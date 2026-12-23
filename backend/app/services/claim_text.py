from __future__ import annotations

import re

from app.codes.credentials import LICENSE_STATES
from app.core.errors import Invalid

__all__ = [
    "CITY",
    "GROUP",
    "MEMBER",
    "NAME",
    "ORGANIZATION",
    "STREET",
    "ZIP",
    "ZIP_PLUS_FOUR",
    "claim_state",
    "claim_text",
    "zip_plus_four",
]

NAME = re.compile(r"^[A-Za-z][A-Za-z' .-]*$")
ORGANIZATION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 &'(),./-]*$")
STREET = re.compile(r"^[A-Za-z0-9#&',./ -]+$")
CITY = re.compile(r"^[A-Za-z][A-Za-z' .-]*$")
MEMBER = re.compile(r"^[A-Za-z0-9-]{2,80}$")
GROUP = re.compile(r"^[A-Za-z0-9 -]{1,50}$")
ZIP = re.compile(r"^\d{5}(-?\d{4})?$")
ZIP_PLUS_FOUR = re.compile(r"^\d{5}-?\d{4}$")


def claim_text(value: str | None, shape: re.Pattern[str], label: str) -> str:
    clean = " ".join((value or "").split())
    if not clean or shape.fullmatch(clean) is None:
        raise Invalid(f"{label} holds characters a claim cannot carry")
    return clean


def zip_plus_four(value: str | None, label: str) -> str:
    clean = (value or "").strip()
    if ZIP_PLUS_FOUR.fullmatch(clean) is None:
        raise Invalid(f"{label} needs all nine digits, like 60540-1234")
    return clean.replace("-", "")


def claim_state(value: str) -> str:
    state = value.strip().upper()
    if state not in LICENSE_STATES:
        raise Invalid(f"{state or 'an empty state'} is not a US state or territory")
    return state
