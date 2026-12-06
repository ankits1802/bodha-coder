from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import LANES, Activity, AddendumRequest, Analysis, Note, Practice, UserToken
from app.services.attention import COPIED_TEXT, EXPIRED_INVITES, OUTSIDE_AI, items_for, practice_attention
from app.services.digests import DigestParts, DigestPractice, digest_text, send_due_digests
from app.services.today_figures import LevelShare
from tests.api.inbox_helpers import ask_provider
from tests.api.quality_helpers import matching_report
from tests.api.request_rows import date_requests
from tests.api.round_helpers import GREEN, draw
from tests.builders import invite_member, maintenance, reviewed_note

HALF_PAST_SIX_IN_CHICAGO = datetime(2026, 11, 27, 12, 30, tzinfo=UTC)
HALF_PAST_SEVEN_IN_CHICAGO = datetime(2026, 11, 27, 13, 30, tzinfo=UTC)
NEXT_MORNING_IN_CHICAGO = datetime(2026, 11, 28, 13, 30, tzinfo=UTC)
ADMIN = "admin@lakeside.example.com"
CODER = "priya@lakeside.example.com"
COMPLIANCE = "chen@lakeside.example.com"


async def _digests(harness, now: datetime) -> dict[str, str]:
    before = len(harness.messenger.sent)
    async with SessionFactory() as db:
        count = await send_due_digests(db, harness.messenger, now)
    sent = harness.messenger.sent[before:]
    assert count == len(sent)
    return dict(sent)


async def test_the_summary_waits_for_seven_in_the_practice_time_zone(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    assert await _digests(harness, HALF_PAST_SIX_IN_CHICAGO) == {}

    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice.id).values(time_zone="America/New_York"))
        await db.commit()
    assert list(await _digests(harness, HALF_PAST_SIX_IN_CHICAGO)) == [ADMIN]


async def test_each_reader_gets_counts_and_a_link_once_a_practice_day(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    coder_id = await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    await invite_member(harness, practice, name="Sam Okafor", email="sam@lakeside.example.com", role="viewer")
    assigned = await harness.client.post(
        "/api/notes/assign", headers=practice.admin, json={"note_ids": [note_id], "user_id": coder_id}
    )
    assert assigned.status_code == 200, assigned.text

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)
    assert sorted(sent) == [ADMIN, CODER]
    assert sent[CODER].splitlines() == [
        "Lakeside, Friday 27 November 2026",
        "",
        "Waiting for review: 1",
        "Ready to approve: 0",
        "Needs a coder: 1",
        "Waiting on provider: 0",
        "Compliance: 0",
        "Due within 24 hours: 1",
        "Assigned to you: 1",
        "",
        f"Open Today: {get_settings().app_url}/today",
    ]
    assert "Assigned to you: 0" in sent[ADMIN].splitlines()
    assert not any(word in body for body in sent.values() for word in ("Marisol", "REYES", "99215", "Varga"))

    assert await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO) == {}
    assert sorted(await _digests(harness, NEXT_MORNING_IN_CHICAGO)) == [ADMIN, CODER]


async def test_a_reader_can_turn_the_summary_off(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    coder_id = await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    assigned = await harness.client.post(
        "/api/notes/assign", headers=practice.admin, json={"note_ids": [note_id], "user_id": coder_id}
    )
    assert assigned.status_code == 200, assigned.text
    preferences = await harness.client.get("/api/auth/preferences", headers=practice.admin)
    assert preferences.json()["notify_digest"] is True

    saved = await harness.client.put("/api/auth/preferences", headers=practice.admin, json={"notify_digest": False})
    assert saved.json()["notify_digest"] is False
    assert (await harness.client.get("/api/auth/preferences", headers=practice.admin)).json()["notify_digest"] is False
    assert list(await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)) == [CODER]


async def test_an_admin_hears_what_needs_help_even_with_the_summary_off(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    await harness.client.put("/api/auth/preferences", headers=practice.admin, json={"notify_digest": False})
    url = get_settings().app_url

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    assert sent[ADMIN].splitlines() == [
        "Lakeside, Friday 27 November 2026",
        "",
        "Needs your help",
        "Notes due within 24 hours with no one assigned: 1",
        f"{url}/queue?assigned=none&sort=due",
        "",
        f"Open Today: {url}/today",
    ]
    assert harness.messenger.subjects[-1] == "Needs your help at Lakeside"


async def test_an_admin_hears_about_an_invite_that_expired_until_it_is_sent_again(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    body = {"name": "Sam Lee", "email": "sam@lakeside.example.com", "role": "coder"}
    invited = await harness.client.post("/api/team", headers=practice.admin, json=body)
    assert invited.status_code == 200, invited.text
    person_id = invited.json()["id"]
    async with SessionFactory() as db:
        lapsed = HALF_PAST_SEVEN_IN_CHICAGO - timedelta(hours=1)
        await db.execute(update(UserToken).where(UserToken.user_id == person_id).values(expires_at=lapsed))
        await db.commit()

    lines = (await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO))[ADMIN].splitlines()

    assert "Invites that expired before the person joined: 1" in lines
    assert f"{get_settings().app_url}/settings/team" in lines
    resent = await harness.client.post(f"/api/team/{person_id}/resend-invite", headers=practice.admin)
    assert resent.status_code == 204
    async with SessionFactory() as db:
        assert (await practice_attention(db, practice.id, now=HALF_PAST_SEVEN_IN_CHICAGO))[EXPIRED_INVITES] == 0


async def test_notes_waiting_on_a_provider_two_days_reach_admins_once_and_are_marked_escalated(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    await ask_provider(harness, practice.admin, note_id)
    await date_requests(note_id, asked_at=HALF_PAST_SEVEN_IN_CHICAGO - timedelta(hours=49))

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    lines = sent[ADMIN].splitlines()
    waiting = lines.index("Notes waiting on providers more than 2 days: 1")
    assert lines[waiting + 1] == f"{get_settings().app_url}/queue?lane=provider&reason=waiting_on_provider&long_wait=1"
    assert "Needs your help" not in sent[CODER]
    assert not any(word in body for body in sent.values() for word in ("Marisol", "REYES", "N18", "kidney"))
    async with SessionFactory() as db:
        request = await db.scalar(select(AddendumRequest).where(AddendumRequest.note_id == note_id))
        assert request.escalated_at == HALF_PAST_SEVEN_IN_CHICAGO
        recorded = await db.scalars(select(Activity.detail).where(Activity.action == "provider requests escalated"))
        assert list(recorded) == ["1 requests"]


async def test_the_two_days_run_from_when_the_provider_was_first_emailed_not_from_when_the_question_was_written(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await ask_provider(harness, practice.admin, note_id)
    written = HALF_PAST_SEVEN_IN_CHICAGO - timedelta(hours=49)
    await date_requests(note_id, asked_at=written + timedelta(hours=20), written_at=written)

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    assert not any(line.startswith("Notes waiting on providers") for line in sent[ADMIN].splitlines())
    async with SessionFactory() as db:
        request = await db.scalar(select(AddendumRequest).where(AddendumRequest.note_id == note_id))
        assert request.escalated_at is None


async def test_compliance_hears_only_about_its_own_overdue_cases(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Chen Wu", email=COMPLIANCE, role="compliance")
    async with SessionFactory() as db:
        await db.execute(
            update(Note)
            .where(Note.id == note_id)
            .values(lane="compliance", due_at=HALF_PAST_SEVEN_IN_CHICAGO - timedelta(hours=1))
        )
        await db.commit()

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    compliance = sent[COMPLIANCE].splitlines()
    expected = ["Needs your help", "Compliance cases past their due time: 1", f"{get_settings().app_url}/compliance"]
    assert compliance[2:5] == expected
    assert "Notes due within 24 hours with no one assigned: 1" not in compliance
    assert "Compliance cases past their due time: 1" in sent[ADMIN].splitlines()


def test_copied_text_patterns_reach_admins_and_compliance_but_not_coders():
    counts = {COPIED_TEXT: 2, "unassigned_due": 0}

    assert [(item.key, count) for item, count in items_for("compliance", counts)] == [(COPIED_TEXT, 2)]
    assert [(item.key, count) for item, count in items_for("admin", counts)] == [(COPIED_TEXT, 2)]
    assert items_for("coder", counts) == []


async def _read_at(note_id: str, moment: datetime) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(finished_at=moment))
        await db.commit()


async def test_samples_waiting_to_be_checked_reach_admins_with_a_link_to_their_round(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog, matching_report())
    await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    await draw(harness, practice, GREEN)

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    lines = sent[ADMIN].splitlines()
    at = lines.index("Level correct samples to check: 1")
    assert lines[at + 1] == f"{get_settings().app_url}/queue?group=level_correct"
    assert "Needs your help" not in sent[CODER]


async def test_an_admin_reads_the_weeks_level_correct_share_in_the_summary(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, matching_report())
    await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    await _read_at(note_id, HALF_PAST_SEVEN_IN_CHICAGO - timedelta(hours=1))

    sent = await _digests(harness, HALF_PAST_SEVEN_IN_CHICAGO)

    assert "Level correct in the last 7 days: 100% (1 of 1)" in sent[ADMIN].splitlines()
    assert not any(line.startswith("Level correct in the last") for line in sent[CODER].splitlines())


def test_the_share_line_shows_a_tenth_of_a_percent_and_is_left_out_when_nothing_was_read():
    practice = DigestPractice("practice-1", "Lakeside", date(2026, 11, 27), ZoneInfo("America/Chicago"))
    lanes = {lane: {"total": 0, "due_soon": 0} for lane in LANES}

    def lines(share: LevelShare) -> list[str]:
        return digest_text(practice, DigestParts(lanes, 0, [], True, share)).splitlines()

    assert "Level correct in the last 7 days: 66.7% (2 of 3)" in lines(LevelShare(correct=2, read=3))
    assert not any(line.startswith("Level correct in the last") for line in lines(LevelShare(correct=0, read=0)))


def test_notes_from_an_outside_ai_tool_reach_admins_and_compliance_after_copied_text_but_not_coders():
    counts = {OUTSIDE_AI: 1, COPIED_TEXT: 2}
    expected = [(COPIED_TEXT, 2), (OUTSIDE_AI, 1)]

    assert [(item.key, count) for item, count in items_for("compliance", counts)] == expected
    assert [(item.key, count) for item, count in items_for("admin", counts)] == expected
    assert items_for("coder", counts) == []
    assert [item.label for item, _ in items_for("admin", {OUTSIDE_AI: 1})] == [
        "Notes with signs of an outside AI tool in the last day"
    ]
