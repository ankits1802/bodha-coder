from io import BytesIO

from pypdf import PdfReader
from sqlalchemy import select

from app.ai.contracts import ModelReply
from app.core.db import SessionFactory
from app.models import Note, SourceRead
from tests.api.membership_helpers import access_log
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.sources import (
    ANA,
    ANA_NEXT,
    BEN,
    CLINIC_FILE,
    CLINIC_PDF,
    detail,
    held_and_read,
    hold,
    pages_pdf,
    place,
    placed,
    split,
    split_and_made,
    split_next,
)


async def notes_of(practice_id: str) -> list[Note]:
    async with SessionFactory() as db:
        query = select(Note).where(Note.practice_id == practice_id).order_by(Note.service_date)
        return list((await db.scalars(query)).all())


async def test_a_held_file_waits_with_the_notes_found_in_it(harness, icd_catalog):
    practice = await practice_with_provider(harness)

    source = await held_and_read(harness, icd_catalog, practice.admin)

    assert (source["state"], source["pages"], source["left_out"], source["revision"]) == ("waiting", 4, [1], 0)
    found = [(note["pages"], note["patient"], note["service_date"]) for note in source["proposed"]]
    assert found == [([2, 3], "Ana Cole", "2026-11-20"), ([4], "Ben Hart", "2026-11-21")]
    listed = (await harness.client.get("/api/sources", headers=practice.admin)).json()
    assert [(row["id"], row["notes"]) for row in listed] == [(source["id"], 2)]
    assert await notes_of(practice.id) == []


async def test_a_file_found_to_hold_one_note_waits_for_a_person_and_is_placed_as_it_came(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    data = pages_pdf([ANA, ANA_NEXT])

    source = await held_and_read(harness, icd_catalog, practice.admin, data=data)

    assert (source["state"], source["notes"], source["parts"]) == ("waiting", 1, [])
    asked = await split(harness, practice.admin, source, [[1, 2]])
    assert asked.status_code == 200, asked.text
    assert await split_next(harness, icd_catalog) is True
    ready = await detail(harness, practice.admin, source["id"])
    assert ready["state"] == "placing"
    [part] = ready["parts"]
    assert (part["name"], part["pages"]) == (CLINIC_FILE, [1, 2])
    done = await place(harness, practice.admin, ready, [placed(part, practice.provider_id, "2026-11-20")])
    assert done.status_code == 200, done.text
    [note] = await notes_of(practice.id)
    assert harness.store.objects[note.file_key] == data
    assert (await detail(harness, practice.admin, source["id"]))["state"] == "split"


async def test_each_note_of_a_split_gets_a_file_of_only_its_pages_and_never_the_name_of_the_original(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)

    source = await split_and_made(harness, icd_catalog, practice.admin, [[2, 3], [4]])

    assert source["state"] == "placing"
    assert [part["name"] for part in source["parts"]] == ["Note 1 of 2, pages 2-3.pdf", "Note 2 of 2, page 4.pdf"]
    ids = [part["id"] for part in source["parts"]]
    shown = await harness.client.post(
        f"/api/sources/{source['id']}/preview", headers=practice.admin, json={"part_ids": ids}
    )
    assert shown.status_code == 200, shown.text
    rows = [(row["patient_name"], row["service_date"], row["cpt"], row["needs_split"]) for row in shown.json()]
    assert rows == [("Ana Cole", "2026-11-20", None, False), ("Ben Hart", "2026-11-21", None, False)]


async def test_the_notes_of_a_split_are_placed_as_uploaded_notes_and_the_file_is_split(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source = await split_and_made(harness, icd_catalog, practice.admin, [[2, 3], [4]])
    ana, ben = source["parts"]
    sent = [placed(ana, practice.provider_id, "2026-11-20"), placed(ben, practice.provider_id, "2026-11-21")]

    done = await place(harness, practice.admin, source, sent)

    assert done.status_code == 200, done.text
    assert done.json()["accepted"] == [ana["name"], ben["name"]]
    first, second = await notes_of(practice.id)
    assert (first.patient_name, second.patient_name) == ("Ana Cole", "Ben Hart")
    texts = [page.extract_text() for page in PdfReader(BytesIO(harness.store.objects[second.file_key])).pages]
    assert len(texts) == 1 and "Ben Hart" in texts[0]
    settled = await detail(harness, practice.admin, source["id"])
    assert settled["state"] == "split"
    assert [(part["outcome"], part["note_id"]) for part in settled["parts"]] == [
        ("note", first.id),
        ("note", second.id),
    ]
    assert (await hold(harness, practice.admin)).status_code == 409


async def test_two_notes_of_one_visit_in_one_file_are_two_notes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    second_note = ANA.replace("Follow-up of hypertension", "Seen again for a rash")
    data = pages_pdf([ANA, second_note])
    source = await split_and_made(harness, icd_catalog, practice.admin, [[1], [2]], data=data)

    done = await place(
        harness, practice.admin, source, [placed(part, practice.provider_id, "2026-11-20") for part in source["parts"]]
    )

    assert done.status_code == 200, done.text
    assert (len(done.json()["accepted"]), done.json()["same_visits"]) == (2, [])
    assert len(await notes_of(practice.id)) == 2


async def test_a_note_left_out_is_not_made_and_the_file_is_done_when_every_note_has_an_outcome(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source = await split_and_made(harness, icd_catalog, practice.admin, [[2, 3], [4]])
    ana, ben = source["parts"]

    first = await place(harness, practice.admin, source, [placed(ana, practice.provider_id, "2026-11-20")])
    assert first.status_code == 200, first.text
    assert (await detail(harness, practice.admin, source["id"]))["state"] == "placing"
    left = await place(harness, practice.admin, source, [{"part_id": ben["id"], "leave_out": "removed"}])

    assert left.status_code == 200, left.text
    assert (await detail(harness, practice.admin, source["id"]))["state"] == "split"
    assert len(await notes_of(practice.id)) == 1


async def test_an_upload_that_holds_several_notes_is_refused_until_it_is_kept_as_one(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    form = {
        "provider_id": practice.provider_id,
        "service_date": "2026-11-20",
        "place_code": "11",
        "visit_type": "Established patient",
        "details": "[{}]",
    }

    async def upload():
        files = [("files", (CLINIC_FILE, CLINIC_PDF, "application/pdf"))]
        return await harness.client.post("/api/uploads", headers=practice.admin, data=form, files=files)

    refused = await upload()
    assert refused.status_code == 422 and "holds several notes" in refused.text
    source = await held_and_read(harness, icd_catalog, practice.admin)
    kept = await harness.client.post(f"/api/sources/{source['id']}/whole", headers=practice.admin, json={"revision": 0})
    assert (kept.status_code, kept.json()["state"]) == (200, "splitting")
    assert await split_next(harness, icd_catalog) is True
    assert (await upload()).status_code == 200
    assert len(await notes_of(practice.id)) == 1


async def test_the_preview_says_which_files_need_a_split(harness):
    practice = await practice_with_provider(harness)
    sent = [("clinic.pdf", CLINIC_PDF), ("one.pdf", pages_pdf([ANA, ANA_NEXT])), ("ben.pdf", pages_pdf([BEN]))]
    files = [("files", (name, data, "application/pdf")) for name, data in sent]

    shown = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=files)

    assert shown.status_code == 200, shown.text
    assert [row["needs_split"] for row in shown.json()] == [True, False, False]


async def test_a_split_that_someone_else_changed_or_that_repeats_a_page_is_refused(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source = await held_and_read(harness, icd_catalog, practice.admin)

    for wrong in ([[2, 3], [3, 4]], [[2], [5]], [[0, 1]]):
        assert (await split(harness, practice.admin, source, wrong)).status_code == 422
    stale = {**source, "revision": 3}
    assert (await split(harness, practice.admin, stale, [[2, 3], [4]])).status_code == 409


async def test_a_removed_file_can_be_sent_again(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source = await held_and_read(harness, icd_catalog, practice.admin)

    removed = await harness.client.post(f"/api/sources/{source['id']}/remove", headers=practice.admin)

    assert removed.status_code == 204
    again = await hold(harness, practice.admin)
    assert (again.status_code, again.json()["state"]) == (200, "reading")
    assert again.json()["id"] != source["id"]


async def test_a_held_file_is_hidden_from_another_practice_and_from_a_colleague_who_did_not_send_it(
    harness, icd_catalog
):
    practice = await practice_with_provider(harness)
    source = await held_and_read(harness, icd_catalog, practice.admin)
    await invite_member(harness, practice, name="Bill Ing", email="bill@lakeside.example.com", role="biller")
    colleague = await sign_in(harness.client, "bill@lakeside.example.com", secret_box=practice.secrets)
    other = await practice_with_provider(harness, name="Other Clinic", admin_email="admin@other.example.com")

    for headers in (colleague, other.admin):
        for path in ("", "/document"):
            found = await harness.client.get(f"/api/sources/{source['id']}{path}", headers=headers)
            assert found.status_code == 404
    own = await harness.client.get(f"/api/sources/{source['id']}/document", headers=practice.admin)
    assert (own.status_code, own.content) == (200, CLINIC_PDF)


class UnreadableModel:
    async def generate(self, prompt, *, schema, pdf=None, system=None) -> ModelReply:
        return ModelReply(text="no pages here", model="fake-gemini", input_tokens=10, output_tokens=5)


async def test_a_file_whose_notes_could_not_be_found_waits_for_a_person_and_its_spend_is_kept(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    held = await hold(harness, practice.admin)

    assert await split_next(harness, icd_catalog, UnreadableModel()) is True

    source = await detail(harness, practice.admin, held.json()["id"])
    assert (source["state"], source["proposed"]) == ("failed", [])
    async with SessionFactory() as db:
        [read] = (await db.scalars(select(SourceRead).where(SourceRead.source_id == source["id"]))).all()
    assert (read.status, read.input_tokens, read.output_tokens) == ("failed", 20, 10)
    assert (await split(harness, practice.admin, source, [[2, 3], [4]])).status_code == 200


async def test_opening_and_listing_files_to_split_are_in_the_access_log(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    held = await hold(harness, practice.admin)
    source_id = held.json()["id"]
    await detail(harness, practice.admin, source_id)
    assert await split_next(harness, icd_catalog) is True

    await detail(harness, practice.admin, source_id)
    assert (await harness.client.get("/api/sources", headers=practice.admin)).status_code == 200

    entries = [(entry["action"], entry["detail"]) for entry in await access_log(harness, practice.admin)]
    assert entries.count(("opened a file to split", f"file {source_id}")) == 1
    assert entries.count(("listed files to split", f"1 file: {source_id}")) == 1
