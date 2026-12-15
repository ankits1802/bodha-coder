from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from app.codes.documentation_terms import (
    EXAM,
    EXAM_FINDINGS,
    EXAM_SYSTEMS,
    HEADERS,
    NEEDS_SEPARATOR,
    NOT_EXAMINED,
    ROS,
    ROS_SYMPTOMS,
    SHORT_HEADERS,
    SYSTEM_LABELS,
    VITALS,
)

__all__ = [
    "EXAM_SYSTEMS",
    "MINIMAL_EXAM_SYSTEMS",
    "MINIMAL_ROS_SYSTEMS",
    "SYSTEM_LABELS",
    "DocumentationMeasures",
    "measure_documentation",
]

MINIMAL_ROS_SYSTEMS = 1
MINIMAL_EXAM_SYSTEMS = 2
PULSE_LETTER = "p"
_SLASH = re.compile(r"\s*/\s*")
_CASE_FOLDS = str.maketrans("İıſK", "iisk")


def _normal(name: str) -> str:
    return " ".join(_SLASH.sub("/", name).translate(_CASE_FOLDS).lower().split())


def _flexible(name: str) -> str:
    return r"\s+".join(r"\s*/\s*".join(map(re.escape, word.split("/"))) for word in name.split())


def _alternation(names: Iterable[str]) -> str:
    return "|".join(_flexible(name) for name in sorted(names, key=len, reverse=True))


def _lookup(groups: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    return {name: key for key, names in groups.items() for name in names}


_KIND_OF = _lookup(HEADERS)
_LABEL_OF = _lookup(SYSTEM_LABELS)
_SYMPTOM_OF = _lookup(ROS_SYMPTOMS)
_FINDING_OF = _lookup(EXAM_FINDINGS)
_LABELS = _alternation(_LABEL_OF)
_HEADER = re.compile(
    rf"^\s*(?P<bullet>[-*•#]+\s*)?(?P<name>{_alternation(_KIND_OF)})\s*(?:\([^)]{{0,40}}\)\s*)?"
    r"(?:(?P<sep>[:\-–—])(?P<rest>.*))?$",
    re.IGNORECASE,
)
_SYSTEM = re.compile(
    rf"^(?P<labels>(?:{_LABELS})(?:\s*/\s*(?:{_LABELS}))*)\b(?P<sep>\s*[:\-–—])?(?P<content>.*)$", re.IGNORECASE
)
_LABEL = re.compile(_LABELS, re.IGNORECASE)
_LABEL_WITH_COLON = re.compile(rf"(?<!\S)(?=(?:{_LABELS})\s*:)", re.IGNORECASE)
_SYMPTOM = re.compile(rf"\b(?:{_alternation(_SYMPTOM_OF)})\b", re.IGNORECASE)
_FINDING = re.compile(rf"(?<![\w&])(?:{_alternation(_FINDING_OF)})(?![\w&])", re.IGNORECASE)
_VITAL_NAME = re.compile(r"^(?:heart|respiratory|resp)\s+rate\s*(?::|\d)", re.IGNORECASE)
_SAID_NOT_EXAMINED = re.compile(
    rf"\b(?:{_alternation(term for term in NOT_EXAMINED if term not in ('na', 'n/a'))})\b", re.IGNORECASE
)
_NOT_EXAMINED = re.compile(rf"^[\s:.,;\-–—]*(?:exam(?:ination)?\s+)?(?:{_alternation(NOT_EXAMINED)})\b", re.IGNORECASE)
_OTHER_LABEL = re.compile(r"^[A-Za-z][A-Za-z /&()]{0,30}:")
_BULLET = re.compile(r"^[\s\-*•]+")
_CLAUSE_BREAK = re.compile(r"[;,]\s*|\.(?:\s+|(?=[A-Z]))")
_LETTER_OR_DIGIT = re.compile(r"[A-Za-z0-9]")
_FILLER = re.compile(r"[\s,;:.]+|\band\b", re.IGNORECASE)
_VITAL = re.compile(
    r"\b(?:bp|blood pressure)\s*:?\s*\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s*hg)?"
    r"|\b(?:hr|heart rate|pulse|p)\s*:?\s*\d{2,3}(?:\s*(?:bpm|beats\s*(?:/|per)\s*min(?:ute)?|/min))?"
    r"|\b(?:rr|respiratory rate|respirations|resp|r)\s*:?\s*\d{1,2}(?:\s*(?:breaths\s*(?:/|per)\s*min(?:ute)?|/min))?"
    r"|\b(?:spo2|sao2|o2 sat(?:uration)?|sat(?:uration)?|pulse ox(?:imetry)?)\s*:?\s*\d{2,3}\s*%?"
    r"(?:\s*on\s+(?:ra|room air|\d+\s*l(?:pm)?(?:\s*nc)?))?"
    r"|\b(?:t|temp(?:erature)?)\s*:?\s*\d{2,3}(?:\.\d+)?\s*°?\s*[fc]?\b"
    r"|\b(?:weight|wt)\s*:?\s*\d{2,3}(?:\.\d+)?\s*(?:lbs?|kg|pounds)?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DocumentationMeasures:
    ros_systems: tuple[str, ...] | None
    exam_systems: tuple[str, ...] | None
    vitals_only_systems: tuple[str, ...] = ()

    @property
    def ros_count(self) -> int | None:
        return len(self.ros_systems) if self.ros_systems is not None else None

    @property
    def ros_minimal(self) -> bool:
        count = self.ros_count
        return count is not None and count <= MINIMAL_ROS_SYSTEMS

    @property
    def exam_count(self) -> int | None:
        return len(self.exam_systems) if self.exam_systems is not None else None

    @property
    def exam_minimal(self) -> bool:
        count = self.exam_count
        return count is not None and 0 < count <= MINIMAL_EXAM_SYSTEMS


def measure_documentation(text: str) -> DocumentationMeasures:
    sections = list(_sections(text.splitlines()))
    ros, exam = _section_lines(sections, ROS), _section_lines(sections, EXAM)
    examined = _examined(_with_findings(_entries(_clauses(exam or []))))
    systems = tuple(dict.fromkeys(system for system, _ in examined))
    return DocumentationMeasures(
        _ros_systems(ros) if ros is not None else None,
        systems if exam is not None else None,
        _vitals_only_systems(examined, systems),
    )


def _sections(lines: Sequence[str]) -> Iterator[tuple[str | None, list[str]]]:
    kind: str | None = None
    body: list[str] = []
    for line in lines:
        header = _header_of(line)
        if header is None or (kind == EXAM and header[0] == VITALS):
            body.append(line)
            continue
        yield kind, body
        kind, body = (header[0] if header[0] in (ROS, EXAM) else None), [header[1]]
    yield kind, body


def _header_of(line: str) -> tuple[str, str] | None:
    header = _HEADER.match(line)
    if header is None:
        return None
    name, rest = _normal(header["name"]), header["rest"] or ""
    if name in SHORT_HEADERS and not _opens_short_header(name, header["bullet"], header["sep"], rest):
        return None
    return _KIND_OF[name], rest


def _opens_short_header(name: str, bullet: str | None, sep: str | None, rest: str) -> bool:
    if bullet is not None or sep != ":":
        return False
    return name != PULSE_LETTER or not rest.lstrip()[:1].isdigit()


def _section_lines(sections: Sequence[tuple[str | None, list[str]]], kind: str) -> list[str] | None:
    found = [body for named, body in sections if named == kind]
    return [line for body in found for line in body] if found else None


def _clauses(lines: Sequence[str]) -> Iterator[str]:
    for line in lines:
        yield from _line_clauses(line)


def _line_clauses(line: str) -> Iterator[str]:
    for part in _CLAUSE_BREAK.split(line):
        for clause in _LABEL_WITH_COLON.split(part):
            cleaned = _BULLET.sub("", clause).strip()
            if cleaned:
                yield cleaned


def _entries(clauses: Iterable[str]) -> list[tuple[tuple[str, ...], str]]:
    entries: list[tuple[tuple[str, ...], list[str]]] = []
    current: list[str] | None = None
    for clause in clauses:
        current = _take(clause, current, entries)
    return [(systems, " ".join(parts)) for systems, parts in entries]


def _take(clause: str, current: list[str] | None, entries: list[tuple[tuple[str, ...], list[str]]]) -> list[str] | None:
    vitals = _vitals_only(clause)
    opened = None if vitals else _systems_of(clause)
    if opened is not None:
        entries.append((opened[0], [opened[1]]))
        return entries[-1][1]
    if _OTHER_LABEL.match(clause):
        return None
    if current is not None:
        current.append(clause)
    elif not vitals:
        entries.append(((), [clause]))
    return current


def _labelled(entries: Iterable[tuple[tuple[str, ...], str]]) -> list[tuple[str, str]]:
    return [(system, content) for systems, content in entries if _LETTER_OR_DIGIT.search(content) for system in systems]


def _with_findings(entries: Iterable[tuple[tuple[str, ...], str]]) -> list[tuple[str, str]]:
    return _labelled((systems or _findings(content), content) for systems, content in entries)


def _findings(clause: str) -> tuple[str, ...]:
    if _SAID_NOT_EXAMINED.search(clause):
        return ()
    return tuple(dict.fromkeys(_FINDING_OF[_normal(term)] for term in _FINDING.findall(clause)))


def _systems_of(clause: str) -> tuple[tuple[str, ...], str] | None:
    found = _SYSTEM.match(clause)
    if found is None or _VITAL_NAME.match(clause):
        return None
    labels = [_normal(label) for label in _LABEL.findall(found["labels"])]
    content = found["content"]
    if found["sep"] is None and (any(label in NEEDS_SEPARATOR for label in labels) or not content[:1].isspace()):
        return None
    return tuple(dict.fromkeys(_LABEL_OF[label] for label in labels)), content


def _examined(entries: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(system, content) for system, content in entries if _NOT_EXAMINED.match(content) is None]


def _ros_systems(lines: Sequence[str]) -> tuple[str, ...]:
    named = {system for system, _ in _examined(_labelled(_entries(_clauses(lines))))}
    described = {_SYMPTOM_OF[_normal(term)] for term in _SYMPTOM.findall("\n".join(lines))}
    return tuple(system for system in EXAM_SYSTEMS if system in named | described)


def _vitals_only_systems(examined: Sequence[tuple[str, str]], systems: Sequence[str]) -> tuple[str, ...]:
    return tuple(
        system for system in systems if all(_vitals_only(content) for named, content in examined if named == system)
    )


def _vitals_only(content: str) -> bool:
    if _VITAL.search(content) is None:
        return False
    return not _FILLER.sub("", _VITAL.sub(" ", content))
