from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

__all__ = [
    "DAILY_SEND",
    "Asker",
    "Bundle",
    "bundle_email",
    "bundle_subject",
    "bundle_text",
    "code_email",
    "minutes_needed",
    "next_daily_send",
    "nudge_email",
    "nudge_subject",
    "nudge_text",
]

DAILY_SEND = time(9)
MINUTES_PER_NOTE = 1
MINUTES_PER_QUESTION = 1
OPT_OUT = "Reply STOP to opt out."
FOOTER_MARK = "--"
SIGN_IN_ACTION = "Sign in to Bodha Assure"


@dataclass(frozen=True)
class Asker:
    name: str
    role: str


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
        f"{_waiting(bundle)}.",
        f"{SIGN_IN_ACTION}: {bundle.link}",
        FOOTER_MARK,
        f"You receive this because {bundle.practice_name} lists you as a provider in Bodha Assure.",
        "Bodha Assure never asks for a password by email.",
    ]
    return "\n".join(lines)


def nudge_text(bundle: Bundle) -> str:
    return f"{_waiting(bundle)}. {SIGN_IN_ACTION}: {bundle.link} {OPT_OUT}"


def code_email(code: str, minutes: int) -> tuple[str, str]:
    return (
        "Your verification code",
        f"Your Bodha Assure verification code is {code}. It expires in {minutes} minutes.",
    )


def _asked_line(bundle: Bundle) -> str:
    who = " and ".join(f"{asker.name} ({asker.role})" for asker in bundle.askers) or bundle.practice_name
    questions = "1 question" if bundle.questions == 1 else f"{bundle.questions} questions"
    minutes = minutes_needed(bundle.notes, bundle.questions)
    return (
        f"{who} at {bundle.practice_name} asked about {bundle.notes} of your visit notes: "
        f"{questions}, about {minutes} minutes."
    )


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
