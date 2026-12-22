from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from itertools import accumulate
from zoneinfo import ZoneInfo

from app.services.provider_missing import (
    DIAGNOSIS,
    MEDICAL_NECESSITY,
    MISSING_ELEMENT,
    OTHER,
    REVIEW_FINDING,
    VISIT_LEVEL,
    MissingKind,
)

__all__ = [
    "DAILY_SEND",
    "KIND_LABELS",
    "MAX_VISITS_LISTED",
    "Asker",
    "Bundle",
    "VisitMissing",
    "bundle_email",
    "bundle_subject",
    "bundle_text",
    "code_email",
    "contact_changed_notice",
    "minutes_needed",
    "next_daily_send",
    "nudge_email",
    "nudge_subject",
    "nudge_text",
    "visit_lines",
]

DAILY_SEND = time(9)
MINUTES_PER_NOTE = 1
MINUTES_PER_QUESTION = 1
OPT_OUT = "Reply STOP to opt out."
FOOTER_MARK = "--"
SIGN_IN_ACTION = "Sign in to Bodha Assure"
MAX_VISITS_LISTED = 10
LEVEL_TO_CONFIRM = "Visit level to confirm"
KIND_LABELS = {
    VISIT_LEVEL: "Visit level",
    MISSING_ELEMENT: "Missing from the note",
    MEDICAL_NECESSITY: "Medical necessity",
    DIAGNOSIS: "Diagnosis detail",
    REVIEW_FINDING: "Points to review",
    OTHER: "Other questions",
}


@dataclass(frozen=True)
class Asker:
    name: str
    role: str


@dataclass(frozen=True)
class VisitMissing:
    day: date
    notes: int
    kinds: tuple[MissingKind, ...]


@dataclass(frozen=True)
class Bundle:
    practice_name: str
    provider_name: str
    askers: tuple[Asker, ...]
    notes: int
    questions: int
    deadline: datetime
    withdrawn: int
    reminder: bool
    contact_phone: str | None
    link: str
    visits: tuple[VisitMissing, ...]


def next_daily_send(now: datetime, zone: ZoneInfo) -> datetime:
    local = now.astimezone(zone)
    today = datetime.combine(local.date(), DAILY_SEND, zone)
    return today if local < today else datetime.combine(local.date() + timedelta(days=1), DAILY_SEND, zone)


def minutes_needed(notes: int, questions: int) -> int:
    return notes * MINUTES_PER_NOTE + questions * MINUTES_PER_QUESTION


def bundle_subject(bundle: Bundle) -> str:
    lead = "Reminder: " if bundle.reminder else ""
    return f"{lead}{_notes(bundle.notes)} {_need(bundle.notes)} your answers - {bundle.practice_name}"


def bundle_email(bundle: Bundle) -> str:
    lines = [
        f"Hello {bundle.provider_name},",
        _asked_line(bundle),
        *visit_lines(bundle.visits),
        f"Please answer by {_deadline(bundle.deadline)}.",
        "Your answers become a signed addendum on each note, in your own words.",
        f"Open your requests: {bundle.link}",
        *_withdrawn_lines(bundle.withdrawn),
        _contact_line(bundle),
        FOOTER_MARK,
        f"You receive this because {bundle.practice_name} lists you as a provider in Bodha Assure, "
        "which it uses to review visit notes.",
        "Bodha Assure never asks for a password by email.",
    ]
    return "\n".join(lines)


def bundle_text(bundle: Bundle) -> str:
    return (
        f"{bundle.practice_name}: {_notes(bundle.notes)} {_need(bundle.notes)} your answers by "
        f"{_deadline(bundle.deadline)}. Open: {bundle.link} {OPT_OUT}"
    )


def nudge_subject(bundle: Bundle) -> str:
    lead = "Reminder: " if bundle.reminder else ""
    return f"{lead}{_waiting(bundle)}"


def nudge_email(bundle: Bundle) -> str:
    lines = [
        f"Hello {bundle.provider_name},",
        f"{_waiting(bundle)}. Answer by {_deadline(bundle.deadline)}.",
        *visit_lines(bundle.visits),
        f"{SIGN_IN_ACTION}: {bundle.link}",
        FOOTER_MARK,
        f"You receive this because {bundle.practice_name} lists you as a provider in Bodha Assure.",
        "Bodha Assure never asks for a password by email.",
    ]
    return "\n".join(lines)


def nudge_text(bundle: Bundle) -> str:
    return f"{_waiting(bundle)}. {SIGN_IN_ACTION}: {bundle.link} {OPT_OUT}"


def visit_lines(visits: Sequence[VisitMissing]) -> list[str]:
    firsts = list(accumulate((visit.notes for visit in visits), initial=1))
    shown = [_visit_line(visit, first) for visit, first in zip(visits[:MAX_VISITS_LISTED], firsts, strict=False)]
    hidden = sum(visit.notes for visit in visits[MAX_VISITS_LISTED:])
    if hidden == 0:
        return shown
    return [*shown, "1 more visit" if hidden == 1 else f"{hidden} more visits"]


def code_email(code: str, minutes: int) -> tuple[str, str]:
    return (
        "Your verification code",
        f"Your Bodha Assure verification code is {code}. It expires in {minutes} minutes.",
    )


def contact_changed_notice(practice_name: str) -> tuple[str, str]:
    return (
        "Your contact details changed",
        f"{practice_name} no longer uses this address for provider requests in Bodha Assure. "
        f"If you did not expect this, contact {practice_name}.",
    )


def _asked_line(bundle: Bundle) -> str:
    who = " and ".join(f"{asker.name} ({asker.role})" for asker in bundle.askers) or bundle.practice_name
    questions = "1 question" if bundle.questions == 1 else f"{bundle.questions} questions"
    minutes = minutes_needed(bundle.notes, bundle.questions)
    return (
        f"{who} at {bundle.practice_name} asked about {bundle.notes} of your visit notes: "
        f"{questions}, about {minutes} minutes."
    )


def _visit_line(visit: VisitMissing, first: int) -> str:
    heading = f"Visit {first}" if visit.notes == 1 else f"Visits {first}–{first + visit.notes - 1}"
    total = sum(kind.count for kind in visit.kinds)
    if total == 0:
        return f"{heading} · {LEVEL_TO_CONFIRM}"
    things = "1 thing missing" if total == 1 else f"{total} things missing"
    return f"{heading} · {things}: {' · '.join(_kind_label(kind) for kind in visit.kinds)}"


def _kind_label(kind: MissingKind) -> str:
    label = KIND_LABELS[kind.kind]
    return label if kind.count == 1 else f"{label} ({kind.count})"


def _withdrawn_lines(withdrawn: int) -> list[str]:
    if withdrawn == 0:
        return []
    noun = "1 request was" if withdrawn == 1 else f"{withdrawn} requests were"
    return [f"{noun} withdrawn by the practice."]


def _contact_line(bundle: Bundle) -> str:
    practice = bundle.practice_name
    if bundle.contact_phone:
        return f"Questions about this request? Call {practice} at {bundle.contact_phone} or reply to this email."
    return f"Questions about this request? Reply to this email to reach {practice}."


def _waiting(bundle: Bundle) -> str:
    verb = "needs" if bundle.notes == 1 else "need"
    return f"{_notes(bundle.notes)} {verb} you at {bundle.practice_name}"


def _notes(count: int) -> str:
    return "1 visit note" if count == 1 else f"{count} visit notes"


def _need(count: int) -> str:
    return "needs" if count == 1 else "need"


def _deadline(moment: datetime) -> str:
    return f"{moment:%a} {moment.day} {moment:%b %Y}, {moment:%H:%M} {moment:%Z}".strip()
