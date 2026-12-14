from datetime import UTC, date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.models.upload_runs import UploadRun
from app.services.queue_facts import short_failure
from app.services.upload_runs import batch_name, may_rename

CHICAGO = ZoneInfo("America/Chicago")
LATE_EVENING = datetime(2026, 12, 15, 3, 30, tzinfo=UTC)


def _run(channel: str, *, name: str | None = None, day: date | None = None, created_by: str | None = "user-1"):
    return UploadRun(channel=channel, name=name, day=day, created_at=LATE_EVENING, created_by=created_by)


def _actor(role: str, user_id: str = "user-2"):
    return SimpleNamespace(role=role, user=SimpleNamespace(id=user_id))


def test_an_upload_is_named_for_the_first_name_of_its_uploader_on_the_practice_day():
    assert batch_name(_run("upload"), "Ankit Kumar", CHICAGO) == "Ankit's batch · 14 Dec"
    assert batch_name(_run("upload"), "Adam", ZoneInfo("Asia/Kolkata")) == "Adam's batch · 15 Dec"


@pytest.mark.parametrize(
    ("channel", "expected"),
    [("email", "Email intake · 10 Dec"), ("ehr", "EHR pull · 10 Dec"), ("folder", "Watched folder · 10 Dec")],
)
def test_a_day_of_notes_bodha_took_in_itself_is_named_for_its_channel_and_day(channel, expected):
    assert batch_name(_run(channel, day=date(2026, 12, 10), created_by=None), None, CHICAGO) == expected


def test_a_stored_name_wins_and_an_unknown_uploader_still_names_the_day():
    assert batch_name(_run("upload", name="Monday rounds"), "Ankit Kumar", CHICAGO) == "Monday rounds"
    assert batch_name(_run("upload"), None, CHICAGO) == "Batch · 14 Dec"


@pytest.mark.parametrize(
    ("role", "user_id", "allowed"),
    [("admin", "user-2", True), ("coder", "user-2", True), ("cdi", "user-1", True), ("cdi", "user-2", False)],
)
def test_the_uploader_an_admin_or_a_coder_may_rename(role, user_id, allowed):
    assert may_rename(_actor(role, user_id), _run("upload")) is allowed


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("Reading this note took too long.", "timed out"),
        ("A storage or network error stopped the read.", "storage or network error"),
        ("worker stopped while running", "reading stopped"),
        ("The model's quota kept refusing this read; read it again once the quota allows.", "model quota reached"),
        ("Something went wrong while reading this note (KeyError).", "unexpected error"),
        ("This PDF has no pages.", "This PDF has no pages"),
        (None, None),
        ("", None),
    ],
)
def test_a_failed_read_is_told_in_a_few_words(error, expected):
    assert short_failure(error) == expected
