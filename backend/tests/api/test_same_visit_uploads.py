import json
from datetime import date

import pytest
from sqlalchemy import func, select, update

from app.core.db import SessionFactory
from app.models import Batch, Note
from app.models import Practice as PracticeRow
from app.services import ehr_documents, uploads
from app.services.uploads import FHIR_SOURCE, INTAKE_SOURCE, UploadFile, UploadPlan, stage_intake_upload
from tests.api.ehr_helpers import connected, documents, one_note, poll
from tests.batches import add_provider
from tests.builders import (
    FILE_NAME,
    Practice,
    invite_member,
    practice_with_provider,
    read_next_note,
    sign_in,
    upload_note,
)
from tests.ehr_fakes import document
from tests.fakes import NOTE_TEXT, text_pdf

SEEN = date(2026, 11, 25)
VARGA = "Rendering provider: Elena Varga MD NPI 1234567893"
RESCAN = text_pdf(f"Patient: REYES, MARISOL Date of service: 11/25/2026 {VARGA} Rescanned copy.")
PIKE = text_pdf(f"Patient: Jonah Pike Date of service: 11/25/2026 {VARGA}")
DAY_BEFORE = text_pdf(f"Patient: Marisol Reyes Date of service: 11/24/2026 {VARGA}")
NO_PROVIDER = text_pdf("Patient: Marisol Reyes Date of service: 11/25/2026")
OTHER_BIRTH = text_pdf(f"Patient: Marisol Reyes DOB: 01/02/1960 Date of service: 11/25/2026 {VARGA}")
HADDAD_COPY = text_pdf("Patient: REYES, MARISOL Date of service: 11/25/2026 Seen with Dr. Haddad.")
FAXED = "2026-11-25 - REYES MARISOL - 99215 - Faxed.pdf"
VIEWER = "vera@lakeside.example.com"
NAMED_FOR_THE_DOCUMENT = "2026-11-25 - Office Visit - 99213.pdf"
NAMED_FOR_THE_PROVIDER = "2026-11-25 - VARGA ELENA - 99213.pdf"
ON_THE_DAY = {"date": "2026-11-25", "quote": "Date of service: 11/25/2026"}
DAY_BEFORE_DATE = {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"}


def patient(name: str, quote: str, birth: str = "") -> dict:
    return {"name": name, "birthDate": birth, "quote": quote}


def reads(provider_id: str) -> dict[str, dict]:
    varga = {"id": provider_id, "name": "Elena Varga", "npi": "1234567893", "quote": "NPI 1234567893"}
    return {
        FILE_NAME: {"patient": patient("REYES MARISOL", "REYES MARISOL")},
        FAXED: {"patient": patient("REYES MARISOL", "REYES MARISOL")},
        "rescan.pdf": {
            "provider": varga,
            "serviceDate": ON_THE_DAY,
            "patient": patient("Marisol Reyes", "REYES, MARISOL"),
        },
        "pike.pdf": {
            "provider": varga,
            "serviceDate": ON_THE_DAY,
            "patient": patient("Jonah Pike", "Patient: Jonah Pike"),
        },
        "day-before.pdf": {
            "provider": varga,
            "serviceDate": DAY_BEFORE_DATE,
            "patient": patient("Marisol Reyes", "Patient: Marisol Reyes"),
        },
        "no-provider.pdf": {"serviceDate": ON_THE_DAY, "patient": patient("Marisol Reyes", "Patient: Marisol Reyes")},
        "other-birth.pdf": {
            "provider": varga,
            "serviceDate": ON_THE_DAY,
            "patient": patient("Marisol Reyes", "Patient: Marisol Reyes DOB: 01/02/1960", "1960-01-02"),
        },
        "haddad.pdf": {"serviceDate": ON_THE_DAY, "patient": patient("Marisol Reyes", "REYES, MARISOL")},
    }


def part(name: str, pdf: bytes) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, pdf, "application/pdf"))


def placed(provider_id: str, *, upload_anyway: bool = False) -> dict:
    return {"billed": "99215", "provider_id": provider_id, "service_date": SEEN.isoformat(), "place_code": "11"} | (
        {"upload_anyway": True} if upload_anyway else {}
    )


async def send(harness, practice: Practice, files: dict[str, bytes], details: list[dict]):
    data = {"visit_type": "Established patient", "details": json.dumps(details)}
    parts = [part(name, pdf) for name, pdf in files.items()]
    return await harness.client.post("/api/uploads", headers=practice.admin, data=data, files=parts)


async def first_note(harness, practice: Practice) -> str:
    assert (await upload_note(harness, practice)).status_code == 200
    async with SessionFactory() as db:
        return await db.scalar(select(Note.id).where(Note.practice_id == practice.id, Note.file_name == FILE_NAME))


async def note_count(practice_id: str) -> tuple[int, int]:
    async with SessionFactory() as db:
        notes = await db.scalar(select(func.count()).select_from(Note).where(Note.practice_id == practice_id))
        batches = await db.scalar(select(func.count()).select_from(Batch).where(Batch.practice_id == practice_id))
    return notes or 0, batches or 0


async def nothing_held(db, practice_id, digests, *, project_id) -> set[str]:
    return set()


async def test_the_preview_lists_notes_of_the_same_patient_on_the_same_day_with_their_provider(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(reads(practice.provider_id))
    held = await first_note(harness, practice)
    files = [
        part("rescan.pdf", RESCAN),
        part("pike.pdf", PIKE),
        part("day-before.pdf", DAY_BEFORE),
        part("no-provider.pdf", NO_PROVIDER),
    ]

    previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=files)

    assert previewed.status_code == 200, previewed.text
    found = {"note_id": held, "provider_id": practice.provider_id, "service_date": "2026-11-25", "file_name": FILE_NAME}
    rows = previewed.json()
    assert [row["same_visits"] for row in rows] == [[found], [], [], [found]]
    assert (rows[0]["provider_id"], rows[3]["provider_id"]) == (practice.provider_id, None)


async def test_a_viewer_learns_only_that_the_row_is_a_same_visit(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(reads(practice.provider_id))
    held = await first_note(harness, practice)
    await invite_member(harness, practice, name="Vera Lind", email=VIEWER, role="viewer")
    viewer = await sign_in(harness.client, VIEWER, secret_box=practice.secrets)
    files = [part("rescan.pdf", RESCAN), part("no-provider.pdf", NO_PROVIDER)]

    previewed = await harness.client.post("/api/uploads/preview", headers=viewer, files=files)

    assert previewed.status_code == 200, previewed.text
    flag = {"note_id": None, "provider_id": practice.provider_id, "service_date": "2026-11-25", "file_name": None}
    assert [row["same_visits"] for row in previewed.json()] == [[flag], []]
    assert held not in previewed.text and FILE_NAME not in previewed.text


async def test_a_file_the_read_names_no_patient_for_has_no_patient_and_no_same_visit(harness, file_model):
    practice = await practice_with_provider(harness)
    for name in (NAMED_FOR_THE_DOCUMENT, NAMED_FOR_THE_PROVIDER):
        assert (await upload_note(harness, practice, file_name=name, body=f"{NOTE_TEXT} {name}")).status_code == 200
    again = {
        "2026-11-25 - OFFICE VISIT - 99214.pdf": text_pdf(f"Seen today. {VARGA}"),
        "2026-11-25 - Elena Varga - 99214.pdf": text_pdf(f"Seen again today. {VARGA}"),
    }

    previewed = await harness.client.post(
        "/api/uploads/preview", headers=practice.admin, files=[part(name, pdf) for name, pdf in again.items()]
    )
    sent = await send(harness, practice, again, [placed(practice.provider_id), placed(practice.provider_id)])

    assert [(row["patient_name"], row["same_visits"]) for row in previewed.json()] == [(None, []), (None, [])]
    assert (sent.json()["accepted"], sent.json()["same_visits"]) == (list(again), [])
    async with SessionFactory() as db:
        names = (await db.scalars(select(Note.patient_name).where(Note.practice_id == practice.id))).all()
    assert list(names) == [None] * 4


async def test_a_birth_date_both_sides_know_must_agree_for_a_same_visit(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(reads(practice.provider_id))
    held = await first_note(harness, practice)
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == held).values(patient_birth_date=date(1959, 3, 14)))
        await db.commit()
    files = [part("other-birth.pdf", OTHER_BIRTH), part("rescan.pdf", RESCAN)]

    previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=files)

    assert [len(row["same_visits"]) for row in previewed.json()] == [0, 1]


async def test_the_upload_leaves_out_a_same_visit_and_reports_it_unless_the_person_uploads_it_anyway(
    harness, file_model
):
    practice = await practice_with_provider(harness)
    file_model.answers.update(reads(practice.provider_id))
    await first_note(harness, practice)
    haddad = await add_provider(harness, practice, name="Omar Haddad", specialty=None)
    files = {"rescan.pdf": RESCAN, FAXED: text_pdf(f"{NOTE_TEXT} Faxed."), "pike.pdf": PIKE, "haddad.pdf": HADDAD_COPY}
    details = [placed(practice.provider_id), placed(practice.provider_id), placed(practice.provider_id), placed(haddad)]

    first = await send(harness, practice, files, details)

    assert first.status_code == 200, first.text
    body = first.json()
    assert (body["accepted"], body["duplicates"], body["same_visits"]) == (
        ["pike.pdf", "haddad.pdf"],
        [],
        ["rescan.pdf", FAXED],
    )
    assert await note_count(practice.id) == (3, 3)

    anyway = await send(harness, practice, {"rescan.pdf": RESCAN}, [placed(practice.provider_id, upload_anyway=True)])

    assert (anyway.json()["accepted"], anyway.json()["same_visits"]) == (["rescan.pdf"], [])
    assert await note_count(practice.id) == (4, 4)


@pytest.mark.parametrize("source", [INTAKE_SOURCE, FHIR_SOURCE])
async def test_intake_takes_a_same_visit_without_asking_and_the_reading_holds_it(harness, icd_catalog, source):
    practice = await practice_with_provider(harness)
    held = await first_note(harness, practice)
    plan = UploadPlan(practice.provider_id, SEEN, "11", "Established patient")
    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        files = [UploadFile(FAXED, text_pdf(f"{NOTE_TEXT} Faxed."), "99215", None)]
        result = await stage_intake_upload(db, harness.store, row, [(plan, files)], source=source)
        await db.commit()
    assert (result.accepted, result.same_visits, result.duplicates) == ([FAXED], [], [])

    for _ in range(2):
        await read_next_note(harness, icd_catalog)

    async with SessionFactory() as db:
        lanes = (await db.execute(select(Note.id, Note.lane, Note.lane_reason).order_by(Note.id))).all()
    assert len(lanes) == 2 and held in {note_id for note_id, _, _ in lanes}
    assert {(lane, reason) for _, lane, reason in lanes} == {("coder", "same_visit")}


@pytest.mark.usefixtures("file_model")
async def test_an_identical_file_stored_in_the_same_moment_is_already_uploaded_and_the_rest_kept(harness, monkeypatch):
    practice = await practice_with_provider(harness)
    await first_note(harness, practice)
    stored = set(harness.store.objects)
    monkeypatch.setattr(uploads, "held_digests", nothing_held)

    raced = await send(
        harness,
        practice,
        {"copy.pdf": text_pdf(NOTE_TEXT), "pike.pdf": PIKE},
        [placed(practice.provider_id), placed(practice.provider_id)],
    )
    alone = await send(harness, practice, {"again.pdf": text_pdf(NOTE_TEXT)}, [placed(practice.provider_id)])

    assert raced.status_code == 200, raced.text
    assert (raced.json()["accepted"], raced.json()["duplicates"]) == (["pike.pdf"], ["copy.pdf"])
    assert (alone.status_code, alone.json()["batch_ids"], alone.json()["duplicates"]) == (200, [], ["again.pdf"])
    assert await note_count(practice.id) == (2, 2)
    added = set(harness.store.objects) - stored
    async with SessionFactory() as db:
        pike = await db.scalar(select(Note.file_key).where(Note.file_name == "pike.pdf"))
    assert added == {pike}


async def test_intake_reports_a_file_stored_in_the_same_moment_as_already_uploaded(harness, monkeypatch):
    practice = await practice_with_provider(harness)
    await first_note(harness, practice)
    monkeypatch.setattr(uploads, "held_digests", nothing_held)
    plan = UploadPlan(practice.provider_id, SEEN, "11", "Established patient")
    files = [UploadFile("copy.pdf", text_pdf(NOTE_TEXT), "99215", None), UploadFile("pike.pdf", PIKE, "99215", None)]

    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        result = await uploads.create_intake_upload(db, harness.store, row, plan, files)

    assert (result.accepted, result.duplicates) == (["pike.pdf"], ["copy.pdf"])
    assert await note_count(practice.id) == (2, 2)


async def test_an_ehr_document_whose_pdf_another_pull_stored_in_the_same_moment_is_a_duplicate(
    harness, ehr, monkeypatch
):
    practice = await connected(harness)
    one_note(ehr)
    ehr.documents.append(document("d2"))
    monkeypatch.setattr(uploads, "held_digests", nothing_held)
    real = ehr_documents._held_note
    looks: list[str] = []

    async def missed_once(shelf, sha256: str) -> str | None:
        looks.append(sha256)
        return None if len(looks) == 3 else await real(shelf, sha256)

    monkeypatch.setattr(ehr_documents, "_held_note", missed_once)

    assert await poll(harness) == 1

    rows = {row["document_id"]: row for row in await documents(harness, practice)}
    assert (rows["d1"]["outcome"], rows["d2"]["outcome"]) == ("accepted", "duplicate")
    assert rows["d2"]["note_id"] == rows["d1"]["note_id"]
