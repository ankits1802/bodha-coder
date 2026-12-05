import tomllib
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity, User
from app.services.release_notes import SENT, ReleaseNotes, parse_notes, release_notes, send_release_notes
from tests.builders import create_hq_user, practice_with_provider

NOTES = ReleaseNotes("2099-01-01", "What is new", "Line one.\nLine two.")


async def test_each_active_hq_member_gets_the_notes_once_and_practice_people_never(harness):
    await practice_with_provider(harness)
    await create_hq_user("ana@bodha.example.com")
    await create_hq_user("ben@bodha.example.com")
    before = len(harness.messenger.sent)

    async with SessionFactory() as db:
        first = await send_release_notes(db, harness.messenger, [NOTES])
    async with SessionFactory() as db:
        assert await send_release_notes(db, harness.messenger, [NOTES]) == 0

    sent = harness.messenger.sent[before:]
    recipients = sorted(to for to, _ in sent)
    assert first == len(recipients)
    assert {"ana@bodha.example.com", "ben@bodha.example.com"} <= set(recipients)
    assert "admin@lakeside.example.com" not in recipients
    assert all(body == NOTES.body for _, body in sent)
    assert harness.messenger.subjects[-1] == "What is new"
    async with SessionFactory() as db:
        hq = await db.scalars(select(User.email).where(User.role == "hq", User.status == "active"))
        assert recipients == sorted(hq)
        recorded = await db.scalars(select(Activity.detail).where(Activity.action == SENT))
        assert list(recorded) == [f"2099-01-01: {first} of {first}"]


def test_notes_need_a_subject_line_and_a_body():
    assert parse_notes("r1", "Subject\n\nBody text.\n") == ReleaseNotes("r1", "Subject", "Body text.")
    with pytest.raises(ValueError):
        parse_notes("r2", "Only a subject")


def test_every_shipped_release_note_parses_and_names_no_patient():
    shipped = release_notes()
    assert shipped
    for note in shipped:
        assert note.subject and note.body
        assert "Patient" not in note.body and "DOB" not in note.body


def test_the_release_notes_ship_inside_the_installed_package():
    project = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8"))
    assert "release_notes/*.txt" in project["tool"]["setuptools"]["package-data"]["app"]


def test_a_build_without_the_release_notes_folder_says_so(tmp_path):
    with pytest.raises(FileNotFoundError):
        release_notes(tmp_path / "missing")
