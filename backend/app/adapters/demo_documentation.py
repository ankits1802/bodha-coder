from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.ai.prompts.ros_and_exam import ORGAN_SYSTEMS

__all__ = ["demo_documentation", "with_documentation"]

ROS_HEADINGS = frozenset({"review of systems", "ros"})
EXAM_HEADINGS = frozenset({"physical exam", "physical examination", "exam", "pe"})
VITAL_WORDS = frozenset({"bp", "hr", "pulse", "temp", "rr", "spo2", "weight"})
SYSTEM_WORDS: Mapping[str, str] = {
    **{system: system for system in ORGAN_SYSTEMS},
    "general": "constitutional",
    "heent": "ent",
    "heart": "cardiovascular",
    "cv": "cardiovascular",
    "lungs": "respiratory",
    "abdomen": "gastrointestinal",
    "gi": "gastrointestinal",
    "extremities": "musculoskeletal",
    "neuro": "neurological",
    "psych": "psychiatric",
}
PUNCTUATION = ".,;()"


def with_documentation(bundle: dict[str, Any], note: str) -> dict[str, Any]:
    audit = bundle.get("audit")
    if isinstance(audit, dict):
        audit.update(demo_documentation(note))
    return bundle


def demo_documentation(note: str) -> dict[str, Any]:
    lines = note.casefold().splitlines()
    ros, exam = _section(lines, ROS_HEADINGS), _section(lines, EXAM_HEADINGS)
    return {
        "reviewOfSystems": None if ros is None else _review(ros),
        "examination": None if exam is None else _examination(exam),
    }


def _section(lines: Sequence[str], headings: frozenset[str]) -> str | None:
    for index, line in enumerate(lines):
        head, colon, rest = line.strip().partition(":")
        if colon and head.strip() in headings:
            return "\n".join([rest, *_section_body(lines[index + 1 :])])
    return None


def _section_body(lines: Sequence[str]) -> list[str]:
    end = next((index for index, line in enumerate(lines) if _ends_section(line)), len(lines))
    return list(lines[:end])


def _ends_section(line: str) -> bool:
    head, colon, _ = line.strip().partition(":")
    return not line.strip() or (bool(colon) and head.strip() not in SYSTEM_WORDS and head.strip() not in VITAL_WORDS)


def _words(text: str) -> list[str]:
    for mark in PUNCTUATION:
        text = text.replace(mark, " ")
    return text.replace(":", " : ").split()


def _systems(text: str) -> dict[str, Any]:
    words = _words(text)
    named = {SYSTEM_WORDS[word] for word in words if word in SYSTEM_WORDS}
    pairs = zip(words, words[1:], strict=False)
    labelled = {SYSTEM_WORDS[word] for word, after in pairs if word in SYSTEM_WORDS and after == ":"}
    return {"systems": [system for system in ORGAN_SYSTEMS if system in named], "bySystem": len(labelled) >= 2}


def _review(text: str) -> dict[str, Any]:
    found = _systems(text)
    return {**found, "minimal": len(found["systems"]) <= 1}


def _examination(text: str) -> dict[str, Any]:
    found = _systems(text)
    vitals = not VITAL_WORDS.isdisjoint(_words(text))
    return {**found, "vitalsOnly": vitals and not found["systems"]}
