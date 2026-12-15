from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.services.provider_mail import (
    Asker,
    Bundle,
    VisitMissing,
    bundle_email,
    bundle_subject,
    bundle_text,
    next_daily_send,
    nudge_email,
    visit_lines,
)
from app.services.provider_missing import (
    DIAGNOSIS,
    MEDICAL_NECESSITY,
    MISSING_ELEMENT,
    OTHER,
    REVIEW_FINDING,
    VISIT_LEVEL,
    MissingKind,
)

CHICAGO = ZoneInfo("America/Chicago")
LINK = "https://app.example.com/respond#token"
SIGN_IN = "https://app.example.com/my-notes?practice=p-1"
NOVEMBER_25 = VisitMissing(
    date(2026, 11, 25),
    1,
    (
        MissingKind(VISIT_LEVEL, 1, ("data",)),
        MissingKind(MEDICAL_NECESSITY, 1, ()),
        MissingKind(DIAGNOSIS, 1, ()),
    ),
)
NOVEMBER_26 = VisitMissing(
    date(2026, 11, 26), 2, (MissingKind(VISIT_LEVEL, 2, ("data", "risk")), MissingKind(OTHER, 1, ()))
)


def _bundle(**changes) -> Bundle:
    values = {
        "practice_name": "Sunrise SNF",
        "provider_name": "Elena Varga",
        "askers": (Asker("Cora Lin", "Coder"), Asker("Priya Shah", "CDI specialist")),
        "notes": 3,
        "questions": 5,
        "deadline": datetime(2026, 12, 7, 14, 0, tzinfo=CHICAGO),
        "withdrawn": 0,
        "reminder": False,
        "contact_phone": "(555) 123-4567",
        "link": LINK,
        "visits": (NOVEMBER_25, NOVEMBER_26),
    }
    return Bundle(**{**values, **changes})


def test_the_subject_counts_the_notes_and_names_the_practice():
    assert bundle_subject(_bundle()) == "3 visit notes need your answers - Sunrise SNF"
    assert bundle_subject(_bundle(notes=1, reminder=True)) == "Reminder: 1 visit note needs your answers - Sunrise SNF"


def test_the_email_says_who_asked_how_much_by_when_and_why_it_came():
    assert bundle_email(_bundle()).splitlines() == [
        "Hello Elena Varga,",
        "Cora Lin (Coder) and Priya Shah (CDI specialist) at Sunrise SNF asked about 3 of your visit notes: "
        "5 questions, about 8 minutes.",
        "Visit 1 · 3 things missing: Visit level · Medical necessity · Diagnosis detail",
        "Visits 2–3 · 3 things missing: Visit level (2) · Other questions",
        "Please answer by Mon 7 Dec 2026, 14:00 CST.",
        "Your answers become a signed addendum on each note, in your own words.",
        f"Open your requests: {LINK}",
        "Questions about this request? Call Sunrise SNF at (555) 123-4567 or reply to this email.",
        "--",
        "You receive this because Sunrise SNF lists you as a provider in Bodha Assure, which it uses to review "
        "visit notes.",
        "Bodha Assure never asks for a password by email.",
    ]


def test_withdrawn_requests_are_mentioned_and_a_practice_without_a_phone_is_reached_by_reply():
    lines = bundle_email(_bundle(withdrawn=2, contact_phone=None)).splitlines()
    assert "2 requests were withdrawn by the practice." in lines
    assert "Questions about this request? Reply to this email to reach Sunrise SNF." in lines


def test_the_text_message_carries_no_more_than_the_practice_the_count_the_deadline_and_opt_out():
    assert bundle_text(_bundle(notes=1)) == (
        f"Sunrise SNF: 1 visit note needs your answers by Mon 7 Dec 2026, 14:00 CST. Open: {LINK} "
        "Reply STOP to opt out."
    )


def test_the_daily_send_is_the_next_nine_o_clock_in_the_practice_time_zone():
    early = datetime(2026, 12, 4, 14, 59, tzinfo=UTC)
    late = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)
    assert next_daily_send(early, CHICAGO) == datetime(2026, 12, 4, 9, 0, tzinfo=CHICAGO)
    assert next_daily_send(late, CHICAGO) == datetime(2026, 12, 5, 9, 0, tzinfo=CHICAGO)


def test_the_nudge_gives_the_deadline_and_what_each_visit_misses_before_the_sign_in_button():
    lines = nudge_email(_bundle(notes=3, link=SIGN_IN)).splitlines()
    assert lines[:5] == [
        "Hello Elena Varga,",
        "3 visit notes need you at Sunrise SNF. Answer by Mon 7 Dec 2026, 14:00 CST.",
        "Visit 1 · 3 things missing: Visit level · Medical necessity · Diagnosis detail",
        "Visits 2–3 · 3 things missing: Visit level (2) · Other questions",
        f"Sign in to Bodha Assure: {SIGN_IN}",
    ]


def test_a_visit_with_only_a_higher_level_to_approve_says_the_level_is_to_confirm():
    assert visit_lines([VisitMissing(date(2026, 11, 25), 1, ())]) == ["Visit 1 · Visit level to confirm"]
    assert visit_lines([VisitMissing(date(2026, 12, 1), 1, (MissingKind(OTHER, 1, ()),))]) == [
        "Visit 1 · 1 thing missing: Other questions"
    ]


def test_what_is_missing_from_the_note_and_the_points_to_review_are_named_as_to_fix_names_them():
    kinds = (MissingKind(MISSING_ELEMENT, 1, ()), MissingKind(REVIEW_FINDING, 2, ()), MissingKind(OTHER, 1, ()))
    assert visit_lines([VisitMissing(date(2026, 12, 1), 1, kinds)]) == [
        "Visit 1 · 4 things missing: Missing from the note · Points to review (2) · Other questions"
    ]


def test_at_most_ten_visit_days_are_listed_and_the_rest_are_counted():
    days = [VisitMissing(date(2026, 11, day), 1, (MissingKind(DIAGNOSIS, 1, ()),)) for day in range(1, 14)]
    lines = visit_lines(days)
    assert len(lines) == 11
    assert lines[0] == "Visit 1 · 1 thing missing: Diagnosis detail"
    assert lines[9] == "Visit 10 · 1 thing missing: Diagnosis detail"
    assert lines[10] == "3 more visits"
    assert visit_lines(days[:11])[-1] == "1 more visit"
