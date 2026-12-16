from __future__ import annotations

import hashlib
from datetime import date

from sqlalchemy import select

from app.adapters.object_store import practice_prefix, word_original_key
from app.core.db import SessionFactory
from app.models import Batch, CodeSet, IntakeMessage, IntakeSender, Note
from app.services.email_intake import poll_email_intake
from app.services.email_intake_files import NO_PROVIDER
from app.services.note_files import ONLY_NOTE_FILES
from tests.api.email_intake_helpers import (
    BASE,
    DOMAIN,
    NOTE_NAME,
    NOW,
    PAGE_ONE,
    PLACED,
    SENDER,
    arrive,
    mail,
    messages,
    poll,
    reader,
    ready,
    seen,
)
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel
from tests.word_documents import docx_bytes

ADDRESS_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz234567")
ADDRESS_LENGTH = 16
NO_NAME_PAGE = text_pdf("Date of service 2026-11-20 Follow-up of diabetes")


def _is_intake_address(address: str) -> bool:
    local, _, domain = address.partition("@")
    return domain == DOMAIN and len(local) == ADDRESS_LENGTH and set(local) <= ADDRESS_LETTERS


async def test_an_admin_gets_an_unguessable_address_and_a_new_one_retires_the_old(harness, intake_domain):
    practice = await practice_with_provider(harness)
    first = (await harness.client.get(BASE, headers=practice.admin)).json()
    assert (first["available"], first["address"], first["previous"]) == (True, None, [])

    issued = (await harness.client.post(f"{BASE}/address", headers=practice.admin)).json()
    assert _is_intake_address(issued["address"])
    rotated = (await harness.client.post(f"{BASE}/address", headers=practice.admin)).json()
    assert rotated["address"] != issued["address"] and _is_intake_address(rotated["address"])
    assert [row["address"] for row in rotated["previous"]] == [issued["address"]]
    assert rotated["previous"][0]["until"] is not None

    off = await harness.client.delete(f"{BASE}/address", headers=practice.admin)
    assert off.status_code == 200, off.text
    assert off.json()["address"] is None
    assert [row["address"] for row in off.json()["previous"]] == [rotated["address"], issued["address"]]
    assert (await harness.client.delete(f"{BASE}/address", headers=practice.admin)).status_code == 404


async def test_email_intake_waits_for_bodha_to_have_an_intake_domain(harness):
    practice = await practice_with_provider(harness)
    assert (await harness.client.get(BASE, headers=practice.admin)).json()["available"] is False
    refused = await harness.client.post(f"{BASE}/address", headers=practice.admin)
    assert refused.status_code == 409
    assert refused.json()["message"] == "email intake is not set up for Bodha yet"


async def test_only_admins_set_up_email_intake(harness, intake_domain):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Coder", email="coder@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "coder@lakeside.example.com")
    assert (await harness.client.get(BASE, headers=coder)).status_code == 403
    assert (await harness.client.post(f"{BASE}/address", headers=coder)).status_code == 403
    assert (await harness.client.get(f"{BASE}/messages", headers=coder)).status_code == 403


async def test_allowed_senders_keep_their_history(harness, intake_domain):
    practice = await practice_with_provider(harness)
    added = await harness.client.post(
        f"{BASE}/senders", headers=practice.admin, json={"sender": "Scans@Lakeside.example.com"}
    )
    assert added.status_code == 200, added.text
    sender = added.json()["senders"][0]
    assert (sender["pattern"], sender["kind"]) == (SENDER, "address")
    repeat = await harness.client.post(f"{BASE}/senders", headers=practice.admin, json={"sender": SENDER})
    assert repeat.status_code == 409
    public = await harness.client.post(f"{BASE}/senders", headers=practice.admin, json={"sender": "gmail.com"})
    assert public.status_code == 422

    removed = await harness.client.delete(f"{BASE}/senders/{sender['id']}", headers=practice.admin)
    assert removed.status_code == 200, removed.text
    assert removed.json()["senders"] == []
    async with SessionFactory() as db:
        rows = (await db.scalars(select(IntakeSender))).all()
    assert [(row.pattern, row.removed_at is not None) for row in rows] == [(SENDER, True)]


async def test_a_pdf_from_an_allowed_sender_becomes_a_note_placed_from_what_the_read_quotes(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    raw = mail()
    arrive(store, "m-accepted", address, raw)
    model = FakeFileModel({NOTE_NAME: PLACED})

    assert await poll(store, model) == 1

    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
        batch = await db.get_one(Batch, note.batch_id)
        billed = await db.scalar(select(CodeSet).where(CodeSet.note_id == note.id))
    checksum = hashlib.sha256(PAGE_ONE).hexdigest()
    assert (note.provider_id, note.service_date, note.place_code) == (practice.provider_id, date(2026, 11, 20), "11")
    assert (note.file_name, note.patient_name, batch.source, batch.created_by) == (
        f"{checksum}.pdf",
        None,
        "intake",
        None,
    )
    assert [code["code"] for code in billed.codes] == ["99214"]
    assert model.names == [NOTE_NAME]
    [row] = await messages(harness, practice)
    assert (row["outcome"], row["reason"], row["sender"], row["accepted_files"]) == ("accepted", None, SENDER, 1)
    assert row["files"] == [{"outcome": "accepted", "reason": None, "note_id": note.id}]
    assert "subject" not in row and "body" not in row
    assert sorted(key for key in store.objects if key.startswith("ses-")) == ["ses-retained/m-accepted"]
    assert store.objects["ses-retained/m-accepted"] == raw.as_bytes()


async def test_mail_from_anyone_else_or_unchecked_mail_is_refused_recorded_and_never_read(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    arrive(store, "m-stranger", address, mail(sender="someone@elsewhere.example.org"))
    arrive(store, "m-spoofed", address, mail(), dmarc="FAIL")
    arrive(store, "m-virus", address, mail(), virus="FAIL")
    arrive(store, "m-empty", address, mail(files=()))

    assert await poll(store) == 4

    reasons = {row["reason"] for row in await messages(harness, practice)}
    assert reasons == {"sender_not_allowed", "not_authenticated", "failed_scan", "no_pdf"}
    async with SessionFactory() as db:
        assert await db.scalar(select(Note.id).where(Note.practice_id == practice.id)) is None
    assert sorted(store.objects) == [
        f"ses-retained/{name}" for name in ("m-empty", "m-spoofed", "m-stranger", "m-virus")
    ]


async def test_each_file_the_read_cannot_place_is_refused_with_its_reason(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    files = ((NO_NAME_PAGE, "scan.pdf"), (b"\xd0\xcf\x11\xe0 older word", "scan.doc"))
    arrive(store, "m-unplaced", address, mail(files=files))

    assert await poll(store) == 1

    [row] = await messages(harness, practice)
    assert (row["outcome"], row["reason"], row["accepted_files"], row["refused_files"]) == (
        "refused",
        "files_refused",
        0,
        2,
    )
    assert [file["reason"] for file in row["files"]] == [NO_PROVIDER, ONLY_NOTE_FILES]


async def test_mail_to_a_retired_or_unknown_address_is_recorded_but_not_read(harness, intake_domain):
    practice, old_address = await ready(harness)
    assert (await harness.client.post(f"{BASE}/address", headers=practice.admin)).status_code == 200
    store = FakeListingStore()
    arrive(store, "m-old", old_address, mail())
    arrive(store, "m-nobody", f"nobody@{DOMAIN}", mail())

    assert await poll(store) == 2

    assert [row["reason"] for row in await messages(harness, practice)] == ["retired_address"]
    async with SessionFactory() as db:
        stray = await db.scalar(select(IntakeMessage).where(IntakeMessage.message_key == "m-nobody"))
        notes = await db.scalar(select(Note.id).where(Note.practice_id == practice.id))
    assert (stray.practice_id, stray.address_id, stray.sender, stray.reason) == (None, None, None, "unknown_address")
    assert notes is None


async def test_a_test_message_from_bodha_confirms_the_address_receives_mail(harness, intake_domain):
    practice, address = await ready(harness)
    sent = await harness.client.post(f"{BASE}/tests", headers=practice.admin)
    assert sent.status_code == 200, sent.text
    assert sent.json()["arrived_at"] is None
    assert harness.messenger.sent[-1][0] == address
    store = FakeListingStore()
    probe = mail(sender="no-reply@bodhaai.co", subject=f"Re: {harness.messenger.subjects[-1]}", files=())
    arrive(store, "m-probe", address, probe, dmarc="GRAY")

    assert await poll(store) == 1

    checked = await harness.client.get(f"{BASE}/tests/{sent.json()['id']}", headers=practice.admin)
    assert checked.json()["arrived_at"] is not None
    [row] = await messages(harness, practice)
    assert (row["outcome"], row["reason"], row["files"]) == ("test", None, [])


async def test_a_message_seen_twice_is_recorded_and_read_once(harness, intake_domain):
    practice, address = await ready(harness)
    store = FakeListingStore()
    arrive(store, "m-twice", address, mail())
    assert await poll(store) == 1
    arrive(store, "m-twice", address, mail())
    assert await poll(store) == 1

    assert len(await messages(harness, practice)) == 1
    async with SessionFactory() as db:
        notes = (await db.scalars(select(Note.id).where(Note.practice_id == practice.id))).all()
    assert len(notes) == 1


async def test_mail_is_read_from_its_own_store_and_kept_with_the_documents(harness, intake_domain):
    practice, address = await ready(harness)
    inbound, documents = FakeListingStore(), FakeListingStore()
    raw = mail()
    arrive(inbound, "m-split", address, raw)

    async with SessionFactory() as db:
        assert await poll_email_intake(db, documents, NOW, inbound=inbound, fields=reader()) == 1

    assert inbound.objects == {}
    assert documents.objects["ses-retained/m-split"] == raw.as_bytes()
    assert any(key.startswith(practice_prefix(practice.id)) for key in documents.objects)


async def test_a_mailed_word_note_becomes_a_note_placed_from_its_first_page(harness, intake_domain):
    practice, address = await ready(harness)
    word = docx_bytes(["Elena Varga MD NPI 1234567893 Date of service 2026-11-20 Follow-up of diabetes"])
    word_name = "2026-11-20 - 99214 - Progress.docx"
    store = FakeListingStore()
    arrive(store, "m-word", address, mail(files=((word, word_name),)))

    assert await poll(store, FakeFileModel({word_name: PLACED})) == 1

    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
        billed = await db.scalar(select(CodeSet).where(CodeSet.note_id == note.id))
    assert (note.provider_id, note.service_date) == (practice.provider_id, date(2026, 11, 20))
    assert note.file_name == f"{hashlib.sha256(word).hexdigest()}.docx"
    assert [code["code"] for code in billed.codes] == ["99214"]
    assert store.objects[note.file_key].startswith(b"%PDF")
    assert store.objects[word_original_key(note.file_key)] == word
    [row] = await messages(harness, practice)
    assert (row["outcome"], row["accepted_files"]) == ("accepted", 1)
    assert row["files"] == [{"outcome": "accepted", "reason": None, "note_id": note.id}]


async def test_a_broken_word_attachment_is_refused_with_its_reason(harness, intake_domain):
    practice, address = await ready(harness)
    broken = b"PK\x03\x04 not a word file"
    store = FakeListingStore()
    arrive(store, "m-broken", address, mail(files=((broken, "visit.docx"),)))

    assert await poll(store) == 1

    [row] = await messages(harness, practice)
    expected = f"{hashlib.sha256(broken).hexdigest()}.docx is not a Word (.docx) document"
    assert [file["reason"] for file in row["files"]] == [expected]


async def test_a_mailed_note_dated_before_any_code_set_is_refused_at_intake_and_the_rest_are_read(
    harness, intake_domain
):
    practice, address = await ready(harness)
    store = FakeListingStore()
    old = text_pdf("Elena Varga MD NPI 1234567893 Date of service 2022-03-14 Follow-up of diabetes")
    old_name = "2022-03-14 - REYES MARISOL - 99214 - Progress.pdf"
    arrive(store, "m-old", address, mail(files=((old, old_name), (PAGE_ONE, NOTE_NAME))))

    assert await poll(store, FakeFileModel({old_name: seen("2022-03-14"), NOTE_NAME: PLACED})) == 1

    [row] = await messages(harness, practice)
    assert [file["reason"] for file in row["files"]] == [
        "Visit levels before 1 Jan 2023 follow the older E/M rules",
        None,
    ]
    assert row["accepted_files"] == 1
