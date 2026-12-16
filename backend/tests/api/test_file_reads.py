from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import select

from app.ai.contracts import ModelReply
from app.ai.errors import ModelRequestRejected, ModelUnavailable
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.main import app
from app.models import CodeSet, Note
from app.models.file_reads import FileRead
from tests.api.payer_helpers import add_payer
from tests.batches import lines_pdf, pages_pdf
from tests.builders import FILE_NAME, practice_with_provider, upload_note
from tests.fakes import text_pdf

FAKE_MODEL = "fake-gemini"
NOTHING_READ = ["provider", "service_date", "place"]
LABELLED = [
    "Patient: Mara Lindqvist DOB: 03/14/1959",
    "Date of service: 11/24/2026 Place of service: 11",
    "Provider: Elena Varga, MD NPI: 1234567893",
    "Insurance: Medicare Part B",
    "CPT coded - 99214",
]
GRAY = "2026-11-24 - GRAY ANNA - 99213 - Visit.pdf"
BOTH = "2026-11-24 - GRAY ANNA - 99214 - Visit.pdf"


def part(name: str, pdf: bytes) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, pdf, "application/pdf"))


async def preview(harness, practice, parts) -> list[dict[str, Any]]:
    response = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)
    assert response.status_code == 200, response.text
    return response.json()


def placement(row: dict[str, Any]) -> tuple:
    return (row["provider_id"], row["service_date"], row["place_code"], row["patient_name"], row["to_check"])


async def file_reads(practice_id: str) -> list[FileRead]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(FileRead).where(FileRead.practice_id == practice_id).order_by(FileRead.created_at, FileRead.id)
        )
        return list(rows.all())


def labelled_answer(provider_id: str, payer_id: str) -> dict[str, Any]:
    return {
        "provider": {"id": provider_id, "name": "Elena Varga", "npi": "1234567893", "quote": "NPI: 1234567893"},
        "serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"},
        "place": {"code": "11", "quote": "Place of service: 11"},
        "patient": {"name": "Mara Lindqvist", "birthDate": "1959-03-14", "quote": "Patient: Mara Lindqvist"},
        "payer": {"id": payer_id, "quote": "Insurance: Medicare Part B"},
        "billedCodes": [{"code": "99214", "quote": "CPT coded - 99214"}],
    }


@dataclass
class SlowFileModel:
    running: int = 0
    most: int = 0
    calls: int = 0

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        self.calls += 1
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0.05)
        self.running -= 1
        return ModelReply(text="{}", model=FAKE_MODEL, input_tokens=3000, output_tokens=300)

    async def aclose(self) -> None:
        return None


async def test_every_field_with_a_quote_found_on_the_page_is_filled_and_ready(harness, file_model):
    practice = await practice_with_provider(harness)
    medicare = await add_payer(harness, practice, "Medicare Part B", "medicare")
    file_model.answers["visit-101.pdf"] = labelled_answer(practice.provider_id, medicare)

    [row] = await preview(harness, practice, [part("visit-101.pdf", lines_pdf(LABELLED))])

    assert placement(row) == (practice.provider_id, "2026-11-24", "11", "Mara Lindqvist", [])
    assert row["confidence"] == {"provider": 0.99, "service_date": 0.95, "place": 0.95, "patient": 0.9}
    assert (row["overall"], row["place_read"]) == (0.95, True)
    assert (row["payer_id"], row["payer_confidence"], row["payer_confident"]) == (medicare, 0.9, True)
    assert (row["cpt"], row["note_code"]) == (None, "99214")
    assert file_model.names == ["visit-101.pdf"]
    sent = file_model.asked[0]
    assert [provider["id"] for provider in sent["providers"]] == [practice.provider_id]
    assert "11" in {place["code"] for place in sent["places"]}
    assert medicare in {payer["id"] for payer in sent["payers"]}


async def test_an_unknown_provider_a_future_date_an_unknown_place_and_an_unknown_code_are_refused(harness, file_model):
    practice = await practice_with_provider(harness)
    other = await practice_with_provider(harness, name="Hillcrest", admin_email="admin@hillcrest.example.com")
    file_model.answers["visit-00000.pdf"] = {
        "provider": {"id": other.provider_id, "name": "Elena Varga", "quote": "Seen by Elena Varga"},
        "serviceDate": {"date": "2099-01-01", "quote": "Date of service: 01/01/2099"},
        "place": {"code": "00", "quote": "Place of service: 00"},
        "billedCodes": [{"code": "00000", "quote": "00000"}],
    }
    lines = ["Seen by Elena Varga", "Date of service: 01/01/2099", "Place of service: 00"]

    [row] = await preview(harness, practice, [part("visit-00000.pdf", lines_pdf(lines))])

    assert placement(row) == (None, None, None, None, NOTHING_READ)
    assert row["confidence"] == {"provider": 0.0, "service_date": 0.0, "place": 0.0, "patient": 0.0}
    assert (row["cpt"], row["note_code"], row["overall"]) == (None, None, 0.0)


async def test_a_value_whose_quote_is_not_found_is_kept_but_left_to_check(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(
        {
            "visit-201.pdf": {
                "provider": {"id": practice.provider_id, "name": "Elena Varga", "quote": "Seen by Dr A K"},
                "serviceDate": {"date": "2026-11-24", "quote": ""},
                "patient": {"name": "Mara Lindqvist", "quote": "Patient: Mara Lindqvist"},
            },
            "visit-202.pdf": {"place": {"code": "11", "quote": "Place of service: 11"}},
        }
    )
    parts = [part(name, lines_pdf(["Follow up visit", "Blood pressure stable"])) for name in file_model.answers]

    rows = await preview(harness, practice, parts)

    assert [placement(row) for row in rows] == [
        (practice.provider_id, "2026-11-24", "11", "Mara Lindqvist", ["provider", "service_date"]),
        (None, None, "11", None, ["provider", "service_date", "place"]),
    ]
    assert rows[0]["confidence"] == {"provider": 0.6, "service_date": 0.6, "place": 0.8, "patient": 0.6}
    assert (rows[1]["confidence"]["place"], rows[1]["place_read"]) == (0.6, False)


@pytest.mark.parametrize(
    "answer",
    [
        ModelUnavailable("the model is busy"),
        ModelRequestRejected("the model refused the request"),
        "the model wrote no JSON",
    ],
)
async def test_a_failed_read_leaves_the_placement_empty_and_to_check(harness, file_model, answer):
    practice = await practice_with_provider(harness)
    file_model.answers["visit-301.pdf"] = answer

    [row] = await preview(harness, practice, [part("visit-301.pdf", lines_pdf(LABELLED))])

    assert placement(row) == (None, None, None, None, NOTHING_READ)
    assert (row["overall"], row["cpt"], row["note_code"], row["payer_id"]) == (0.0, None, None, None)


async def test_a_failed_read_records_only_what_it_spent_and_is_asked_again_next_time(harness, file_model):
    practice = await practice_with_provider(harness)
    spent = ModelReply(text="", model=FAKE_MODEL, input_tokens=10, output_tokens=0)
    file_model.answers.update(
        {
            "busy.pdf": ModelUnavailable("the model is busy"),
            "refused.pdf": ModelRequestRejected("the model refused the request", spent=(spent,)),
            "garbled.pdf": "the model wrote no JSON",
        }
    )
    parts = [part(name, text_pdf(f"Follow up visit for {name}")) for name in file_model.answers]

    await preview(harness, practice, parts)
    await preview(harness, practice, parts)

    rows = await file_reads(practice.id)
    assert sorted((row.model, row.input_tokens, row.output_tokens, row.answer) for row in rows) == [
        (FAKE_MODEL, 10, 0, None),
        (FAKE_MODEL, 10, 0, None),
        (FAKE_MODEL, 3000, 300, None),
        (FAKE_MODEL, 3000, 300, None),
    ]
    assert sorted(file_model.names) == sorted([*file_model.answers, *file_model.answers])


async def test_a_file_previewed_again_is_read_once_and_a_changed_file_is_read_again(harness, file_model):
    practice = await practice_with_provider(harness)
    first = part("visit-401.pdf", text_pdf("Follow up visit, blood pressure stable."))
    changed = part("visit-401.pdf", text_pdf("Follow up visit, blood pressure above goal."))

    await preview(harness, practice, [first])
    await preview(harness, practice, [first])
    await preview(harness, practice, [changed])

    assert file_model.names == ["visit-401.pdf", "visit-401.pdf"]
    rows = await file_reads(practice.id)
    assert [(row.model, row.input_tokens, row.output_tokens) for row in rows] == [(FAKE_MODEL, 3000, 300)] * 2
    assert all(row.answer is not None and row.cost_microusd is None for row in rows)
    assert rows[0].file_sha256 != rows[1].file_sha256


async def test_two_files_with_the_same_name_and_text_but_other_bytes_are_each_read_and_kept(harness, file_model):
    practice = await practice_with_provider(harness)
    lines = ["Follow up visit", "Blood pressure stable"]
    first, second = pages_pdf([lines]), pages_pdf([lines], title="Copy")

    await preview(harness, practice, [part("scan.pdf", first), part("scan.pdf", second)])
    await preview(harness, practice, [part("scan.pdf", second)])

    assert file_model.names == ["scan.pdf", "scan.pdf"]
    digests = sorted(row.file_sha256 for row in await file_reads(practice.id))
    assert digests == sorted(hashlib.sha256(data).hexdigest() for data in (first, second))


async def test_the_same_file_sent_twice_in_one_preview_is_read_once(harness, file_model):
    practice = await practice_with_provider(harness)
    same = text_pdf("Follow up visit, blood pressure stable.")

    rows = await preview(harness, practice, [part("visit-501.pdf", same), part("visit-501.pdf", same)])

    assert (len(rows), file_model.names) == (2, ["visit-501.pdf"])
    assert len(await file_reads(practice.id)) == 1


@pytest.mark.usefixtures("file_model")
async def test_files_are_read_at_most_the_set_number_at_a_time(harness, monkeypatch):
    monkeypatch.setattr(get_settings(), "file_read_concurrency", 2)
    practice = await practice_with_provider(harness)
    slow = SlowFileModel()
    app.state.file_model = slow
    parts = [part(f"visit-6{n}.pdf", text_pdf(f"Follow up visit number {n}")) for n in range(6)]

    rows = await preview(harness, practice, parts)

    assert (len(rows), slow.calls, slow.most) == (6, 6, 2)


async def test_an_upload_reads_a_file_never_previewed_and_names_its_patient(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers[FILE_NAME] = {"patient": {"name": "Marisol Reyes", "quote": "REYES MARISOL"}}

    uploaded = await upload_note(harness, practice)

    assert uploaded.status_code == 200, uploaded.text
    assert file_model.names == [FILE_NAME]
    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
    assert note.patient_name == "Marisol Reyes"
    [row] = await file_reads(practice.id)
    assert (row.file_sha256, row.input_tokens, row.output_tokens) == (note.file_sha256, 3000, 300)


async def test_an_upload_sent_without_billed_codes_bills_the_codes_its_file_name_holds(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers[FILE_NAME] = {"billedCodes": [{"code": "99215", "quote": "99215"}]}

    uploaded = await upload_note(harness, practice, billed=None)

    assert uploaded.status_code == 200, uploaded.text
    async with SessionFactory() as db:
        codes = await db.scalar(
            select(CodeSet.codes)
            .join(Note, Note.id == CodeSet.note_id)
            .where(Note.practice_id == practice.id, CodeSet.kind == "billed")
        )
    assert [code["code"] for code in codes] == ["99215"]


async def test_an_upload_reuses_the_read_of_a_file_it_previewed(harness, file_model):
    practice = await practice_with_provider(harness)
    body = "Patient: Jonah Pike. Follow up visit, blood pressure stable."
    file_model.answers["visit-701.pdf"] = {"patient": {"name": "Jonah Pike", "quote": "Patient: Jonah Pike"}}
    await preview(harness, practice, [part("visit-701.pdf", text_pdf(body))])

    uploaded = await upload_note(harness, practice, file_name="visit-701.pdf", body=body)

    assert uploaded.status_code == 200, uploaded.text
    assert file_model.names == ["visit-701.pdf"]
    async with SessionFactory() as db:
        names = (await db.scalars(select(Note.patient_name).where(Note.practice_id == practice.id))).all()
    assert list(names) == ["Jonah Pike"]
    assert len(await file_reads(practice.id)) == 1


async def test_a_code_in_the_file_name_is_the_billed_code_and_a_code_on_a_page_the_note_code(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers.update(
        {
            GRAY: {
                "billedCodes": [
                    {"code": "99213", "quote": "99213"},
                    {"code": "99214", "quote": "CPT coded - 99214"},
                ]
            },
            BOTH: {"billedCodes": [{"code": "99214", "quote": "CPT coded - 99214"}]},
            "visit-801.pdf": {"billedCodes": [{"code": "99213", "quote": "99213"}]},
        }
    )
    parts = [part(name, lines_pdf(["Follow up visit", "CPT coded - 99214"])) for name in (GRAY, BOTH)]
    parts.append(part("visit-801.pdf", lines_pdf(["Follow up visit", "Blood pressure stable"])))

    rows = await preview(harness, practice, parts)

    assert [(row["cpt"], row["note_code"]) for row in rows] == [("99213", "99214"), ("99214", "99214"), (None, None)]
