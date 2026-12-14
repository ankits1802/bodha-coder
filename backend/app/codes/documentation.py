from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

__all__ = [
    "EXAM_SYSTEMS",
    "MINIMAL_ROS_SENTENCES",
    "MINIMAL_ROS_WORDS",
    "SYSTEM_LABELS",
    "DocumentationMeasures",
    "measure_documentation",
]

MINIMAL_ROS_SENTENCES = 1
MINIMAL_ROS_WORDS = 8
SYSTEM_LABELS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "constitutional": ("constitutional", "general", "general appearance", "appearance"),
        "eyes": ("eyes", "eye", "ophthalmologic"),
        "ent": ("ent", "heent", "hent", "head", "ears", "nose", "mouth", "throat", "oropharynx"),
        "neck": ("neck",),
        "cardiovascular": ("cardiovascular", "cv", "cvs", "heart", "cardiac"),
        "respiratory": ("respiratory", "resp", "lungs", "lung", "chest", "pulmonary"),
        "gastrointestinal": ("gastrointestinal", "gi", "abdomen", "abdominal", "abd"),
        "genitourinary": ("genitourinary", "gu", "genitalia"),
        "musculoskeletal": ("musculoskeletal", "msk", "extremities", "ext", "back", "spine"),
        "skin": ("skin", "integumentary", "dermatologic"),
        "neurological": ("neurological", "neurologic", "neuro"),
        "psychiatric": ("psychiatric", "psych", "mental status"),
        "hematologic/lymphatic": (
            "hematologic/lymphatic",
            "heme/lymph",
            "hematologic",
            "lymphatic",
            "lymph nodes",
            "lymph",
        ),
        "endocrine": ("endocrine",),
        "allergic/immunologic": ("allergic/immunologic", "immunologic", "allergic"),
    }
)
EXAM_SYSTEMS = tuple(SYSTEM_LABELS)
ROS, EXAM, VITALS, OTHER = "ros", "exam", "vitals", "other"
HEADERS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        ROS: ("review of systems", "review of system", "ros"),
        EXAM: ("physical examination", "physical exam", "examination", "exam", "pe", "objective"),
        VITALS: ("vital signs", "vitals"),
        OTHER: (
            "assessment and plan",
            "assessment & plan",
            "assessment/plan",
            "assessment",
            "a/p",
            "a&p",
            "impression and plan",
            "impression",
            "plan of care",
            "plan",
            "data reviewed",
            "data",
            "labs",
            "laboratory",
            "lab results",
            "results",
            "imaging",
            "radiology",
            "current medications",
            "medications",
            "meds",
            "allergies",
            "history of present illness",
            "hpi",
            "history",
            "chief complaint",
            "cc",
            "subjective",
            "past medical history",
            "pmh",
            "past surgical history",
            "psh",
            "social history",
            "family history",
            "problem list",
            "diagnoses",
            "diagnosis",
            "orders",
            "procedures",
            "follow up",
            "follow-up",
            "disposition",
            "billing",
            "attestation",
        ),
    }
)
NEEDS_SEPARATOR = frozenset({"general", "appearance", "head", "back", "allergic", "ext", "chest"})
_KIND_OF = {name: kind for kind, names in HEADERS.items() for name in names}
_LABEL_OF = {label: system for system, labels in SYSTEM_LABELS.items() for label in labels}


def _alternation(names: Sequence[str]) -> str:
    return "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))


_HEADER = re.compile(
    rf"^\s*(?:[-*•#]+\s*)?(?P<name>{_alternation(list(_KIND_OF))})\s*(?:[:\-–—](?P<rest>.*))?$", re.IGNORECASE
)
_SYSTEM = re.compile(
    rf"^(?P<label>{_alternation(list(_LABEL_OF))})\b(?P<sep>\s*[:\-–—])?(?P<content>.*)$", re.IGNORECASE
)
_OTHER_LABEL = re.compile(r"^[A-Za-z][A-Za-z /&()]{0,30}:")
_BULLET = re.compile(r"^[\s\-*•]+")
_CLAUSE_BREAK = re.compile(r"(?<=[.;])\s+")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[A-Za-z0-9]+(?:['/-][A-Za-z0-9]+)*")
_LETTER_OR_DIGIT = re.compile(r"[A-Za-z0-9]")
_FILLER = re.compile(r"[\s,;:.]+|\band\b", re.IGNORECASE)
_VITAL = re.compile(
    r"\b(?:bp|blood pressure)\s*:?\s*\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s*hg)?"
    r"|\b(?:hr|heart rate|pulse|p)\s*:?\s*\d{2,3}(?:\s*(?:bpm|/min))?"
    r"|\b(?:rr|respiratory rate|respirations|resp|r)\s*:?\s*\d{1,2}(?:\s*/min)?"
    r"|\b(?:spo2|sao2|o2 sat(?:uration)?|sat(?:uration)?|pulse ox(?:imetry)?)\s*:?\s*\d{2,3}\s*%?"
    r"(?:\s*on\s+(?:ra|room air|\d+\s*l(?:pm)?(?:\s*nc)?))?"
    r"|\b(?:t|temp(?:erature)?)\s*:?\s*\d{2,3}(?:\.\d+)?\s*°?\s*[fc]?\b"
    r"|\b(?:weight|wt)\s*:?\s*\d{2,3}(?:\.\d+)?\s*(?:lbs?|kg|pounds)?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DocumentationMeasures:
    ros_sentences: int | None
    exam_systems: tuple[str, ...] | None
    vitals_only_systems: tuple[str, ...]
    ros_words: int | None = None

    @property
    def ros_minimal(self) -> bool:
        if self.ros_sentences is None:
            return False
        short = self.ros_words is not None and self.ros_words <= MINIMAL_ROS_WORDS
        return self.ros_sentences <= MINIMAL_ROS_SENTENCES or short

    @property
    def exam_count(self) -> int:
        return len(self.exam_systems) if self.exam_systems is not None else 0


def measure_documentation(text: str) -> DocumentationMeasures:
    sections = list(_sections(text.splitlines()))
    ros = [line for kind, body in sections if kind == ROS for line in body]
    exam = [line for kind, body in sections if kind == EXAM for line in body]
    has_ros, has_exam = any(kind == ROS for kind, _ in sections), any(kind == EXAM for kind, _ in sections)
    entries = _exam_entries(exam)
    systems = tuple(dict.fromkeys(system for system, content in entries))
    vitals_only = tuple(
        system for system in systems if all(_vitals_only(content) for named, content in entries if named == system)
    )
    return DocumentationMeasures(
        _sentences(ros) if has_ros else None,
        systems if has_exam else None,
        vitals_only,
        len(_WORD.findall("\n".join(ros))) if has_ros else None,
    )


def _sections(lines: Sequence[str]) -> Iterator[tuple[str, list[str]]]:
    kind: str | None = None
    body: list[str] = []
    for line in lines:
        header = _HEADER.match(line)
        found = _KIND_OF[header["name"].lower()] if header else None
        if found is None or (kind == EXAM and found == VITALS):
            body.append(line)
            continue
        if kind is not None:
            yield kind, body
        kind, body = (found if found in (ROS, EXAM) else None), [header["rest"] or ""]
    if kind is not None:
        yield kind, body


def _sentences(lines: Sequence[str]) -> int:
    return sum(1 for part in _SENTENCE_BREAK.split("\n".join(lines)) if _LETTER_OR_DIGIT.search(part))


def _exam_entries(lines: Sequence[str]) -> list[tuple[str, str]]:
    entries: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    for clause in _clauses(lines):
        system = _system_of(clause)
        if system is not None:
            current = [system[1]]
            entries.append((system[0], current))
            continue
        if _OTHER_LABEL.match(clause):
            current = None
        elif current is not None:
            current.append(clause)
    return [(system, " ".join(parts)) for system, parts in entries if _LETTER_OR_DIGIT.search(" ".join(parts))]


def _clauses(lines: Sequence[str]) -> Iterator[str]:
    for line in lines:
        for clause in _CLAUSE_BREAK.split(line):
            cleaned = _BULLET.sub("", clause).strip()
            if cleaned:
                yield cleaned


def _system_of(clause: str) -> tuple[str, str] | None:
    found = _SYSTEM.match(clause)
    if found is None:
        return None
    label, content = found["label"].lower(), found["content"]
    if found["sep"] is None and (label in NEEDS_SEPARATOR or not content[:1].isspace()):
        return None
    return _LABEL_OF[label], content


def _vitals_only(content: str) -> bool:
    if _VITAL.search(content) is None:
        return False
    return not _FILLER.sub("", _VITAL.sub(" ", content))
