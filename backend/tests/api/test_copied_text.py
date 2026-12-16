from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select, update

from app.ai.contracts import EmReview, ReviewReport
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.errors import Invalid
from app.core.fingerprints import Fingerprint
from app.models import Activity, Note, Passage, PassageCluster, PassageNote
from app.services.copied_text import count_new_patterns, is_templated_time
from app.services.passage_backfill import backfill_note
from app.services.passage_index import PASSAGE_RETENTION_DAYS, index_note, passage_candidates, prune_passages
from app.worker import process_one
from tests.batches import NoteFile, add_provider, lines_pdf, note_ids_by_file, upload_batch
from tests.builders import Practice, analysis_deps, practice_with_provider
from tests.fakes import ScriptedReviewer

PLAN = [
    "Advanced dementia with dependence in all activities of daily living. Staff to continue",
    "redirection, offer finger foods at every meal and weigh weekly. Continue the current",
    "care plan and reassess at the next visit.",
]
TIME_STATEMENT = "Total time spent on the date of the encounter was 35 minutes."
HISTORIES = {
    "A": "She walked to the dining room twice this week and had one fall without injury on the night shift.",
    "B": "He reports knee pain after physical therapy, uses the walker indoors and sleeps well with no cough.",
    "C": "Family visited on Sunday, appetite is fair, weight is down two pounds and the wound is healing well.",
    "D": "She slept through the night, took all her medicines and joined the music group on Tuesday afternoon.",
}
VISITS = {
    "A": (date(2026, 11, 2), "Ana Diaz"),
    "B": (date(2026, 11, 9), "Ben Cole"),
    "C": (date(2026, 11, 16), "Cara Lim"),
}
REPORT = ReviewReport(em=EmReview(code="99214", basis="Time", time_minutes=35, justification="Time documented."))
MONTH = {"month": "2026-11"}
COPIED = "/api/compliance/copied-text"
REPEAT_SETTINGS = "/api/practice/repeat-visits"
SHORT_WINDOWS = [{"visits": 4, "days": 7}, {"visits": 6, "days": 30}]
LONG_WINDOWS = [*SHORT_WINDOWS, {"visits": 10, "days": 120}]
EDGE_DAY = date(2026, 11, 23)
SPREAD_VISITS = {
    "A": (date(2026, 9, 1), "Ana Diaz"),
    "B": (date(2026, 10, 20), "Ben Cole"),
    "C": (date(2026, 11, 16), "Cara Lim"),
    "D": (date(2026, 11, 23), "Dan Ruiz"),
}


def _note(marker: str, day: date, patient: str) -> NoteFile:
    lines = [
        "Lakeside Nursing Center progress note",
        f"Patient: {patient}",
        "History of present illness:",
        f"Seen for routine follow-up, visit marker {marker}.",
        HISTORIES[marker],
        "Assessment and plan:",
        *PLAN,
        "Orders:",
        TIME_STATEMENT,
        "Electronically signed by the attending provider",
    ]
    return NoteFile(f"{day.isoformat()} - {patient} - 99214 - Progress.pdf", lines_pdf(lines), "99214")


async def _read(harness, icd_catalog, count: int) -> None:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(REPORT))
    for _ in range(count):
        assert await process_one(deps, get_settings()) is True


async def _upload(harness, practice: Practice, provider_id: str, marker: str, patient: str | None = None) -> str:
    day, named = VISITS[marker]
    note = _note(marker, day, patient or named)
    await upload_batch(harness, practice, provider_id, day, [note])
    return note.name


async def _three_visits(harness, icd_catalog) -> tuple[Practice, dict[str, str]]:
    practice = await practice_with_provider(harness)
    names = {marker: await _upload(harness, practice, practice.provider_id, marker) for marker in "ABC"}
    await _read(harness, icd_catalog, 3)
    ids = await note_ids_by_file(harness, practice)
    return practice, {marker: ids[name] for marker, name in names.items()}


def _copied(detail: dict) -> dict[str, dict]:
    return {
        finding["detail"]["signal"]: finding
        for finding in detail["findings"]
        if finding["key"].startswith("copied_text:")
    }


async def _note_detail(harness, practice: Practice, note_id: str) -> dict:
    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_passage_in_three_patients_notes_is_an_audit_risk_on_the_third(harness, icd_catalog):
    practice, ids = await _three_visits(harness, icd_catalog)

    first = await _note_detail(harness, practice, ids["A"])
    third = await _note_detail(harness, practice, ids["C"])

    assert _copied(first) == {}
    copied = _copied(third)
    plan, timed = copied["same_passage"], copied["time_statement"]
    assert (plan["kind"], plan["action"], plan["severity"]) == ("audit_risk", "info", "High")
    assert plan["title"] == (
        "This assessment and plan also appears in 2 other patients' notes by Elena Varga since 2 Nov 2026"
    )
    assert [" ".join(quote.split()) for quote in plan["evidence"]] == [" ".join(PLAN)]
    assert (plan["detail"]["section"], plan["detail"]["notes"], plan["detail"]["patients"]) == (
        "assessment_plan",
        3,
        3,
    )
    assert (timed["severity"], timed["title"]) == (
        "Medium",
        "This time statement appears word for word in 2 other patients' notes by Elena Varga since 2 Nov 2026",
    )
    assert third["note"]["lane"] != "compliance"


async def test_the_engine_can_ask_whether_a_time_statement_is_a_template(harness, icd_catalog):
    _, ids = await _three_visits(harness, icd_catalog)

    async with SessionFactory() as db:
        assert await is_templated_time(db, ids["C"]) is True
        assert await is_templated_time(db, ids["A"]) is False
        assert await is_templated_time(db, "no-such-note") is False


async def test_reading_a_note_again_does_not_index_it_twice(harness, icd_catalog):
    _, ids = await _three_visits(harness, icd_catalog)

    async with SessionFactory() as db:
        before = await db.scalar(select(func.count()).select_from(Passage))
        await index_note(db, await db.get_one(Note, ids["B"]))
        await db.commit()
        after = await db.scalar(select(func.count()).select_from(Passage))
        indexed = await db.scalar(select(func.count()).select_from(PassageNote))

    assert (after, indexed) == (before, 3)


async def test_copies_of_one_passage_come_back_as_one_candidate_from_the_earliest_note(harness, icd_catalog):
    _, ids = await _three_visits(harness, icd_catalog)

    async with SessionFactory() as db:
        row = await db.scalar(select(PassageNote).where(PassageNote.note_id == ids["C"]))
        own = (await db.scalars(select(Passage).where(Passage.note_ref == row.id))).all()
        prints = [Fingerprint(found.exact_hash, found.simhash, _bands(found)) for found in own]
        found = await passage_candidates(db, row, prints)

    shared = [candidate for candidate in found if candidate.cluster_id is not None]
    assert len(shared) == len({candidate.cluster_id for candidate in shared}) == 2
    assert {candidate.note_id for candidate in shared} == {ids["A"]}


async def _hashes(note_id: str) -> list[int]:
    async with SessionFactory() as db:
        query = select(Passage.exact_hash).join(PassageNote, PassageNote.id == Passage.note_ref)
        found = await db.scalars(query.where(PassageNote.note_id == note_id).order_by(Passage.ordinal))
        return list(found.all())


async def test_the_backfill_can_fingerprint_notes_it_already_indexed_again(harness, icd_catalog):
    _, ids = await _three_visits(harness, icd_catalog)
    before = await _hashes(ids["A"])
    async with SessionFactory() as db:
        note_ref = select(PassageNote.id).where(PassageNote.note_id == ids["A"]).scalar_subquery()
        await db.execute(update(Passage).where(Passage.note_ref == note_ref).values(exact_hash=0))
        await db.commit()

    async with SessionFactory() as db:
        assert await backfill_note(db, ids["A"]) is True
    unchanged = await _hashes(ids["A"])
    async with SessionFactory() as db:
        assert await backfill_note(db, ids["A"], refresh=True) is True

    assert before and set(unchanged) == {0}
    assert await _hashes(ids["A"]) == before


def _bands(found: Passage) -> tuple[int, ...]:
    return found.band_0, found.band_1, found.band_2, found.band_3


async def test_a_copied_text_id_beyond_the_database_range_is_refused_not_a_server_error(harness):
    practice = await practice_with_provider(harness)
    too_large = f"{COPIED}/{2**64}"

    shown = await harness.client.get(too_large, headers=practice.admin, params={"provider_id": practice.provider_id})
    approved = await harness.client.post(f"{too_large}/template", headers=practice.admin)

    assert (shown.status_code, approved.status_code) == (Invalid.status_code, Invalid.status_code)


async def _patterns(harness, practice: Practice) -> dict[str, dict]:
    listing = await harness.client.get("/api/compliance/copied-text", headers=practice.admin, params=MONTH)
    assert listing.status_code == 200, listing.text
    [provider] = listing.json()["providers"]
    assert (provider["provider_name"], provider["notes"]) == ("Elena Varga", 3)
    return {pattern["section"]: pattern for pattern in provider["patterns"]}


async def test_compliance_sees_the_pattern_by_provider_and_reads_the_passage(harness, icd_catalog):
    practice, ids = await _three_visits(harness, icd_catalog)

    patterns = await _patterns(harness, practice)
    plan = patterns["assessment_plan"]
    shown = await harness.client.get(
        f"/api/compliance/copied-text/{plan['cluster_id']}",
        headers=practice.admin,
        params={"provider_id": practice.provider_id},
    )

    assert set(patterns) == {"assessment_plan", "time"}
    assert (plan["notes"], plan["patients"], plan["first_date"], plan["last_date"]) == (
        3,
        3,
        "2026-11-02",
        "2026-11-16",
    )
    assert shown.status_code == 200, shown.text
    assert " ".join(shown.json()["passage"].split()) == " ".join(PLAN)
    assert shown.json()["source_note_id"] == ids["A"]
    assert [note["id"] for note in shown.json()["notes"]] == [ids["A"], ids["B"], ids["C"]]
    log = await harness.client.get("/api/access-log", headers=practice.admin)
    assert {"listed copied text", "opened copied text"} <= {row["action"] for row in log.json()["items"]}


async def test_an_approved_template_leaves_the_list_and_the_count_of_new_patterns(harness, icd_catalog):
    started = datetime.now(UTC) - timedelta(minutes=1)
    practice, _ = await _three_visits(harness, icd_catalog)
    plan = (await _patterns(harness, practice))["assessment_plan"]
    async with SessionFactory() as db:
        assert await count_new_patterns(db, practice.id, since=started) == 2

    approved = await harness.client.post(
        f"/api/compliance/copied-text/{plan['cluster_id']}/template", headers=practice.admin
    )

    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_by_name"] == "Practice Admin"
    assert list(await _patterns(harness, practice)) == ["time"]
    async with SessionFactory() as db:
        assert await count_new_patterns(db, practice.id, since=started) == 1
        assert await count_new_patterns(db, practice.id, since=datetime.now(UTC) + timedelta(minutes=1)) == 0
        actions = (await db.scalars(select(Activity.action).where(Activity.practice_id == practice.id))).all()
    assert "approved copied text template" in actions


async def test_the_providers_by_month_report_counts_the_visits_in_a_copied_pattern(harness, icd_catalog):
    practice, _ = await _three_visits(harness, icd_catalog)

    response = await harness.client.get("/api/insights/providers", headers=practice.admin, params=MONTH)

    assert response.status_code == 200, response.text
    [row] = response.json()["providers"]
    assert (row["notes"], row["copied_text"]) == (3, 3)


async def test_a_passage_three_providers_use_is_a_practice_template_and_is_ignored(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    haddad = await add_provider(harness, practice, name="Omar Haddad", specialty="Geriatrics")
    osei = await add_provider(harness, practice, name="Ama Osei", specialty="Geriatrics")
    await _upload(harness, practice, haddad, "A", patient="Dora Hale")
    await _upload(harness, practice, osei, "B", patient="Eli Park")
    names = [await _upload(harness, practice, practice.provider_id, marker) for marker in "ABC"]
    await _read(harness, icd_catalog, 5)
    ids = await note_ids_by_file(harness, practice)

    third = await _note_detail(harness, practice, ids[names[2]])
    listing = await harness.client.get("/api/compliance/copied-text", headers=practice.admin, params=MONTH)

    assert "same_passage" not in _copied(third)
    assert all(
        pattern["section"] != "assessment_plan"
        for provider in listing.json()["providers"]
        for pattern in provider["patterns"]
    )
    async with SessionFactory() as db:
        templates = (await db.scalars(select(PassageCluster.template))).all()
    assert True in templates


async def test_the_nightly_prune_drops_old_rows_voided_notes_and_empty_clusters(harness, icd_catalog):
    practice, ids = await _three_visits(harness, icd_catalog)
    void = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [ids["B"]], "reason": "Uploaded twice"}
    )
    assert void.status_code == 200, void.text

    async with SessionFactory() as db:
        assert await prune_passages(db, date(2026, 12, 1)) == 1
        kept = set((await db.scalars(select(PassageNote.note_id))).all())
        assert kept == {ids["A"], ids["C"]}
        assert await prune_passages(db, date(2026, 11, 2) + timedelta(days=PASSAGE_RETENTION_DAYS + 1)) == 1
        assert set((await db.scalars(select(PassageNote.note_id))).all()) == {ids["C"]}
        assert await db.scalar(select(func.count()).select_from(PassageCluster)) > 0
        assert await prune_passages(db, date(2027, 6, 1)) == 1
        assert await db.scalar(select(func.count()).select_from(Passage)) == 0
        assert await db.scalar(select(func.count()).select_from(PassageCluster)) == 0


async def _windows(harness, practice: Practice, windows: list[dict]) -> int:
    body = {"windows": windows, "skip_specialties": [], "include_facility_rounds": False}
    saved = await harness.client.put(REPEAT_SETTINGS, headers=practice.admin, json=body)
    assert saved.status_code == 200, saved.text
    return saved.json()["copied_text_days"]


async def _spread_visit(harness, icd_catalog, practice: Practice, marker: str) -> str:
    day, patient = SPREAD_VISITS[marker]
    note = _note(marker, day, patient)
    await upload_batch(harness, practice, practice.provider_id, day, [note])
    await _read(harness, icd_catalog, 1)
    return (await note_ids_by_file(harness, practice))[note.name]


async def _month_plan(harness, practice: Practice) -> tuple[int, dict]:
    listing = await harness.client.get(COPIED, headers=practice.admin, params=MONTH)
    assert listing.status_code == 200, listing.text
    [provider] = listing.json()["providers"]
    [plan] = [pattern for pattern in provider["patterns"] if pattern["section"] == "assessment_plan"]
    return listing.json()["window_days"], {**plan, "month_notes": provider["notes"]}


async def test_a_longer_repeat_visit_window_lengthens_the_copied_text_window_for_new_reads_only(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert await _windows(harness, practice, SHORT_WINDOWS) == 60
    ids = {marker: await _spread_visit(harness, icd_catalog, practice, marker) for marker in "ABC"}
    assert _copied(await _note_detail(harness, practice, ids["C"])) == {}

    assert await _windows(harness, practice, LONG_WINDOWS) == 120
    ids["D"] = await _spread_visit(harness, icd_catalog, practice, "D")

    assert _copied(await _note_detail(harness, practice, ids["C"])) == {}
    plan = _copied(await _note_detail(harness, practice, ids["D"]))["same_passage"]
    assert plan["title"] == (
        "This assessment and plan also appears in 3 other patients' notes by Elena Varga since 1 Sep 2026"
    )
    assert (plan["detail"]["notes"], plan["detail"]["patients"], plan["detail"]["window_days"]) == (4, 4, 120)
    window, pattern = await _month_plan(harness, practice)
    assert (window, pattern["notes"], pattern["patients"], pattern["first_date"], pattern["month_notes"]) == (
        120,
        4,
        4,
        "2026-09-01",
        2,
    )
    providers = await harness.client.get("/api/insights/providers", headers=practice.admin, params=MONTH)
    assert providers.json()["providers"][0]["copied_text"] == 2

    assert await _windows(harness, practice, SHORT_WINDOWS) == 60
    window, pattern = await _month_plan(harness, practice)
    assert (window, pattern["notes"], pattern["patients"], pattern["first_date"]) == (60, 3, 3, "2026-10-20")
    kept = _copied(await _note_detail(harness, practice, ids["D"]))["same_passage"]
    assert (kept["detail"]["patients"], kept["detail"]["window_days"]) == (4, 120)


async def _spread_from(harness, icd_catalog, first_day: date) -> dict:
    practice = await practice_with_provider(harness)
    assert await _windows(harness, practice, SHORT_WINDOWS) == 60
    visits = {"A": (first_day, "Ana Diaz"), "B": (date(2026, 10, 20), "Ben Cole"), "D": (EDGE_DAY, "Dan Ruiz")}
    for marker, (day, patient) in visits.items():
        await upload_batch(harness, practice, practice.provider_id, day, [_note(marker, day, patient)])
        await _read(harness, icd_catalog, 1)
    last = (await note_ids_by_file(harness, practice))[_note("D", EDGE_DAY, "Dan Ruiz").name]
    return _copied(await _note_detail(harness, practice, last))


async def test_the_window_counts_a_visit_on_its_first_day(harness, icd_catalog):
    copied = await _spread_from(harness, icd_catalog, EDGE_DAY - timedelta(days=60))

    detail = copied["same_passage"]["detail"]
    assert (detail["notes"], detail["patients"], detail["since"]) == (3, 3, "2026-09-24")


async def test_the_window_leaves_out_a_visit_the_day_before_it_starts(harness, icd_catalog):
    copied = await _spread_from(harness, icd_catalog, EDGE_DAY - timedelta(days=61))

    assert "same_passage" not in copied
