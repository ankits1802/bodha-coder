import json

from sqlalchemy import func, select

from app.adapters.fake_ocr import FakePageReader
from app.core.db import SessionFactory
from app.main import app
from app.models import Batch
from tests.api.review_helpers import access_rows
from tests.batches import add_provider, lines_pdf
from tests.builders import practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf
from tests.scans import ocr_lines, scanned_pdf

VARGA_PAGE = (
    "Patient: REYES, MARISOL DOB: 03/14/1959 Date of service: 11/24/2026 Place of service: 11 "
    "Rendering provider: Elena Varga MD NPI 1234567893"
)
HADDAD_LINES = ["Progress note", "Seen by Omar Haddad, DO", "Visit date: November 23, 2026", "Patient name: Jonah Pike"]
SURNAME_ONLY = "Follow up visit. Dr. Varga reviewed the labs."
DISAGREEING = "DOS: 11/20/2026 Elena Varga, MD"
GRAY = "2026-11-22 - GRAY ANNA - 99213 - Visit.pdf"
PIKE = "2026-11-21 - PIKE JONAH - 99214 - Visit.pdf"
SYNTHETIC = (
    "Patient: Mara Lindqvist DOB: 03/14/1959 Date of service: 11/24/2026 Place of service: 11 "
    "Provider: Elena Varga, MD NPI: 1234567893 Follow-up of hypertension, stable."
)


def pdf_part(name: str, content: bytes) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, content, "application/pdf"))


async def preview(harness, practice, parts):
    response = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)
    assert response.status_code == 200, response.text
    return response.json()


def matched(row: dict) -> tuple:
    return (
        row["provider_id"],
        row["service_date"],
        row["place_code"],
        row["patient_name"],
        row["to_check"],
        row["place_read"],
    )


def said(value: dict, quote: str) -> dict:
    return {**value, "quote": quote}


def answers(varga: str, haddad: str) -> dict:
    return {
        "visit-001.pdf": {
            "provider": said({"id": varga, "name": "Elena Varga", "npi": "1234567893"}, "NPI 1234567893"),
            "serviceDate": said({"date": "2026-11-24"}, "Date of service: 11/24/2026"),
            "place": said({"code": "11"}, "Place of service: 11"),
            "patient": said({"name": "Marisol Reyes", "birthDate": "1959-03-14"}, "REYES, MARISOL DOB: 03/14/1959"),
        },
        "visit-002.pdf": {
            "provider": said({"id": haddad, "name": "Omar Haddad"}, "Seen by Omar Haddad, DO"),
            "serviceDate": said({"date": "2026-11-23"}, "Visit date: November 23, 2026"),
            "patient": said({"name": "Jonah Pike"}, "Patient name: Jonah Pike"),
        },
        GRAY: {
            "provider": {"id": varga, "name": "Varga", "quote": ""},
            "serviceDate": said({"date": "2026-11-22"}, "2026-11-22"),
            "patient": said({"name": "GRAY ANNA"}, "GRAY ANNA"),
            "billedCodes": [said({"code": "99213"}, "99213")],
        },
        PIKE: {
            "provider": said({"id": varga, "name": "Elena Varga"}, "Elena Varga, MD"),
            "serviceDate": said({"date": "2026-11-20", "disagrees": True}, "DOS: 11/20/2026"),
            "patient": said({"name": "PIKE JONAH"}, "PIKE JONAH"),
            "billedCodes": [said({"code": "99214"}, "99214")],
        },
    }


async def test_page_one_names_provider_date_place_and_patient_with_a_confidence(harness, file_model):
    practice = await practice_with_provider(harness)
    haddad = await add_provider(harness, practice, name="Omar Haddad", specialty=None)
    await upload_note(harness, practice)
    file_model.answers.update(answers(practice.provider_id, haddad))
    parts = [
        pdf_part("visit-001.pdf", text_pdf(VARGA_PAGE)),
        pdf_part("visit-002.pdf", lines_pdf(HADDAD_LINES)),
        pdf_part(GRAY, text_pdf(SURNAME_ONLY)),
        pdf_part("scan-17.pdf", text_pdf("Scanned page")),
        pdf_part(PIKE, text_pdf(DISAGREEING)),
        pdf_part("copy.pdf", text_pdf(NOTE_TEXT)),
    ]

    rows = await preview(harness, practice, parts)

    nothing_read = ["provider", "service_date", "place"]
    assert [matched(row) for row in rows] == [
        (practice.provider_id, "2026-11-24", "11", "Marisol Reyes", [], True),
        (haddad, "2026-11-23", "11", "Jonah Pike", [], False),
        (practice.provider_id, "2026-11-22", "11", "Gray Anna", ["provider"], False),
        (None, None, None, None, nothing_read, False),
        (practice.provider_id, "2026-11-20", "11", "Pike Jonah", ["service_date"], False),
        (None, None, None, None, nothing_read, False),
    ]
    assert rows[0]["confidence"] == {"provider": 0.99, "service_date": 0.95, "place": 0.95, "patient": 0.9}
    assert rows[2]["confidence"] == {"provider": 0.6, "service_date": 0.85, "place": 0.8, "patient": 0.9}
    assert [(row["overall"], row["cpt"]) for row in rows[:3]] == [(0.95, None), (0.8, None), (0.6, "99213")]
    assert (rows[3]["overall"], rows[4]["cpt"]) == (0.0, "99214")
    assert [row["duplicate"] for row in rows] == [False, False, False, False, False, True]


async def test_a_synthetic_note_is_placed_by_the_demo_model_from_its_labels(harness):
    practice = await practice_with_provider(harness)

    [row] = await preview(harness, practice, [pdf_part("synthetic.pdf", text_pdf(SYNTHETIC))])

    assert matched(row) == (practice.provider_id, "2026-11-24", "11", "Mara Lindqvist", [], True)
    assert row["confidence"] == {"provider": 0.99, "service_date": 0.95, "place": 0.95, "patient": 0.9}


async def test_a_scanned_note_is_placed_by_the_words_read_off_its_pages(harness, file_model):
    practice = await practice_with_provider(harness)
    signed = [
        "Visit date: 11/24/2026 Place of service: 11",
        "CPT coded - 99214",
        "Electronically signed by Elena Varga, MD",
    ]
    reader = FakePageReader(ocr_lines(signed))
    app.state.page_reader = reader
    file_model.answers["fax-0042.pdf"] = {
        "provider": said({"id": practice.provider_id, "name": "Elena Varga"}, "Electronically signed by Elena Varga"),
        "serviceDate": said({"date": "2026-11-24"}, "Visit date: 11/24/2026"),
        "place": said({"code": "11"}, "Place of service: 11"),
        "billedCodes": [said({"code": "99214"}, "CPT coded - 99214")],
    }

    rows = await preview(harness, practice, [pdf_part("fax-0042.pdf", scanned_pdf([None, None]))])

    assert matched(rows[0]) == (practice.provider_id, "2026-11-24", "11", None, [], True)
    assert (rows[0]["note_code"], len(reader.pages)) == ("99214", 2)
    assert [page.split("\n") for page in file_model.asked[0]["pages"]] == [signed, signed]


async def test_page_one_gives_the_visit_code_the_note_states(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(
        {
            "visit-003.pdf": {"billedCodes": [said({"code": "99214"}, "CPT coded - 99214")]},
            GRAY: {
                "billedCodes": [
                    said({"code": "99213"}, "99213"),
                    said({"code": "99214", "modifiers": ["25"]}, "CPT coded - 99214-25"),
                ]
            },
            "visit-005.pdf": {
                "billedCodes": [said({"code": "99214"}, "CPT coded - 99214"), said({"code": "99213"}, "Billing: 99213")]
            },
        }
    )
    parts = [
        pdf_part("visit-003.pdf", lines_pdf(["CPT coded - 99214", *HADDAD_LINES])),
        pdf_part("visit-004.pdf", lines_pdf(HADDAD_LINES)),
        pdf_part(GRAY, lines_pdf(["CPT coded - 99214-25", SURNAME_ONLY])),
        pdf_part("visit-005.pdf", lines_pdf(["CPT coded - 99214", "Billing: 99213", *HADDAD_LINES])),
    ]

    rows = await preview(harness, practice, parts)

    assert [(row["cpt"], row["note_code"]) for row in rows] == [
        (None, "99214"),
        (None, None),
        ("99213", "99214-25"),
        (None, None),
    ]


async def test_a_lab_code_in_the_file_name_is_one_of_the_row_s_billed_codes(harness, file_model):
    practice = await practice_with_provider(harness)
    name = "2026-11-24 - 99214 - 87635 - Visit.pdf"
    file_model.answers[name] = {
        "serviceDate": said({"date": "2026-11-24"}, "2026-11-24"),
        "billedCodes": [said({"code": "99214"}, "99214"), said({"code": "87635"}, "87635")],
    }

    [row] = await preview(harness, practice, [pdf_part(name, lines_pdf(HADDAD_LINES))])

    assert row["cpt"] == "99214, 87635"


async def test_previewing_is_written_to_the_access_log(harness):
    practice = await practice_with_provider(harness)

    await preview(harness, practice, [pdf_part("visit-001.pdf", text_pdf(VARGA_PAGE))])

    previewed = [row for row in await access_rows(harness, practice) if row["action"] == "previewed uploads"]
    assert [row["detail"] for row in previewed] == ["1 file"]


async def test_a_preview_refuses_a_file_that_is_not_a_pdf(harness):
    practice = await practice_with_provider(harness)
    refused = await harness.client.post(
        "/api/uploads/preview", headers=practice.admin, files=[pdf_part("notes.txt", b"plain text")]
    )
    assert (refused.status_code, refused.json()["message"]) == (422, "notes.txt is not a PDF or a Word (.docx) file")


def detail(provider_id: str, day: str, place: str, billed: str) -> dict:
    return {"billed": billed, "visit_type": None, "provider_id": provider_id, "service_date": day, "place_code": place}


async def test_the_server_groups_files_into_one_batch_per_provider_date_and_place(harness):
    practice = await practice_with_provider(harness)
    haddad = await add_provider(harness, practice, name="Omar Haddad", specialty=None)
    details = [
        detail(practice.provider_id, "2026-11-24", "11", "99214"),
        detail(haddad, "2026-11-23", "31", "99309"),
        detail(practice.provider_id, "2026-11-24", "11", "99213"),
    ]
    files = [pdf_part(f"visit-{n}.pdf", text_pdf(f"{NOTE_TEXT} visit {n}")) for n in range(3)]

    uploaded = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={"visit_type": "Established patient", "details": json.dumps(details)},
        files=files,
    )

    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert (len(body["batch_ids"]), body["batch_id"], body["accepted"]) == (
        2,
        body["batch_ids"][0],
        ["visit-0.pdf", "visit-2.pdf", "visit-1.pdf"],
    )
    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    assert sorted(
        (row["provider_name"], row["service_date"], row["place_code"], row["counts"]["queued"]) for row in history
    ) == [
        ("Elena Varga", "2026-11-24", "11", 2),
        ("Omar Haddad", "2026-11-23", "31", 1),
    ]


async def test_a_file_without_a_provider_date_or_place_stops_the_whole_upload(harness):
    practice = await practice_with_provider(harness)
    details = [detail(practice.provider_id, "2026-11-24", "11", "99214"), {"billed": None, "visit_type": None}]
    files = [pdf_part("good.pdf", text_pdf("good")), pdf_part("scan.pdf", text_pdf("scan"))]

    refused = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={"visit_type": "Established patient", "details": json.dumps(details)},
        files=files,
    )

    assert refused.status_code == 422
    assert refused.json()["message"] == "scan.pdf: choose the provider, date of service and place of service"
    assert (await harness.client.get("/api/batches", headers=practice.admin)).json()["total"] == 0


async def test_the_same_file_is_still_refused_as_a_duplicate_across_batches(harness):
    practice = await practice_with_provider(harness)
    first = await upload_note(harness, practice)
    assert first.status_code == 200, first.text
    again = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "visit_type": "Established patient",
            "details": json.dumps([detail(practice.provider_id, "2026-11-20", "11", "99214")]),
        },
        files=[pdf_part("renamed.pdf", text_pdf(NOTE_TEXT))],
    )
    assert again.status_code == 200, again.text
    assert (again.json()["accepted"], again.json()["duplicates"]) == ([], ["renamed.pdf"])


async def test_an_upload_of_only_files_already_uploaded_opens_no_batch(harness):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    details = [detail(practice.provider_id, "2026-11-20", "31", "99214")]

    again = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={"visit_type": "Established patient", "details": json.dumps(details)},
        files=[pdf_part("again.pdf", text_pdf(NOTE_TEXT))],
    )

    assert again.status_code == 200, again.text
    assert {key: again.json()[key] for key in ("batch_id", "batch_ids", "accepted")} == {
        "batch_id": None,
        "batch_ids": [],
        "accepted": [],
    }
    async with SessionFactory() as db:
        batches = await db.scalar(select(func.count()).select_from(Batch).where(Batch.practice_id == practice.id))
    assert batches == 1
