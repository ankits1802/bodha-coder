from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOFU = ROOT / "infra" / "tofu"


def read(relative: str) -> str:
    return (TOFU / relative).read_text(encoding="utf-8")


def resource(text: str, kind: str, name: str) -> str:
    return _between(text, f'resource "{kind}" "{name}" {{')


def data(text: str, kind: str, name: str) -> str:
    return _between(text, f'data "{kind}" "{name}" {{')


def module(text: str, name: str) -> str:
    return _between(text, f'module "{name}" {{')


def variable(text: str, name: str) -> str:
    return _between(text, f'variable "{name}" {{')


def local_value(text: str, name: str) -> str:
    found = re.search(rf"^  {name}\s*=\s*(.*?)(?=^  [a-z_]+\s*=|^\}})", text, re.MULTILINE | re.DOTALL)
    assert found is not None, f"local {name} is missing"
    return found.group(1).strip()


def _between(text: str, opening: str) -> str:
    start = text.index(opening)
    return text[start : text.index("\n}\n", start)]
