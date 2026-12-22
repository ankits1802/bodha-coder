from __future__ import annotations

import json
from datetime import UTC, datetime
from email.message import EmailMessage

import pytest

from app.adapters import documents, mail_message
from app.adapters.mail_message import Attachment, read_attachments, read_head
from app.adapters.pdf_text import DocumentUnreadable
from app.core.errors import Invalid
from app.services.email_intake import Gate, files_refusal, refusal_of
from app.services.intake_mail import (
    Envelope,
    ProbeReference,
    local_part_at,
    probe_reference,
    probe_subject,
    read_envelope,
    sender_allowed,
    sender_pattern,
)
from tests.fakes import text_pdf

SENDER = "scans@lakeside.example.com"
NOTE_PDF = text_pdf("Date of service 2026-11-20")
PASSED = {"spam": "PASS", "virus": "PASS", "spf": "PASS", "dkim": "PASS", "dmarc": "PASS"}


def _envelope(**verdicts: str) -> Envelope:
    return Envelope("m1", datetime(2026, 11, 28, tzinfo=UTC), ("a@intake.example.com",), {**PASSED, **verdicts})


def _message(sender: str = "Front Desk <Scans@Lakeside.example.com>") -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "k3j8w2q9x7m4n5p6@intake.example.com"
    message["Subject"] = "Visit notes"
    message.set_content("Notes attached.")
    return message


def test_a_message_gives_its_single_sender_and_only_its_attached_files():
    message = _message()
    message.add_attachment(NOTE_PDF, maintype="application", subtype="pdf", filename="2026-11-20 - 99214.pdf")
    message.add_attachment(b"PK\x03\x04", maintype="application", subtype="msword", filename="scan.doc")
    message.add_attachment(b"\x89PNG logo", maintype="image", subtype="png", disposition="inline")
    attachments = read_attachments(message.as_bytes())

    assert read_head(message.as_bytes()).sender == "scans@lakeside.example.com"
    assert [(item.name, item.is_note) for item in attachments] == [
        ("2026-11-20 - 99214.pdf", True),
        ("scan.doc", False),
    ]
    assert attachments[0].data == NOTE_PDF


def test_a_forwarded_message_gives_the_pdf_inside_it():
    inner = _message("Dr Varga <varga@clinic.example.com>")
    inner.add_attachment(NOTE_PDF, maintype="application", subtype="pdf", filename="note.pdf")
    outer = _message()
    outer.add_attachment(inner)
    assert [item.name for item in read_attachments(outer.as_bytes()) if item.is_note] == ["note.pdf"]


def test_two_from_addresses_give_no_sender():
    assert read_head(_message("a@lakeside.example.com, b@lakeside.example.com").as_bytes()).sender is None


@pytest.mark.parametrize(
    ("entered", "expected"),
    [
        ("Scans@Lakeside.example.com", ("scans@lakeside.example.com", "address")),
        ("@Lakeside.example.com", ("lakeside.example.com", "domain")),
        ("lakeside.example.com", ("lakeside.example.com", "domain")),
        ("frontdesk.lakeside@gmail.com", ("frontdesk.lakeside@gmail.com", "address")),
    ],
)
def test_a_sender_is_kept_as_one_address_or_one_domain(entered, expected):
    assert sender_pattern(entered) == expected


@pytest.mark.parametrize("entered", ["gmail.com", "@outlook.com", "not an address", "a@b", "a@@lakeside.example.com"])
def test_a_public_mail_service_or_a_malformed_sender_is_refused(entered):
    with pytest.raises(Invalid):
        sender_pattern(entered)


def test_a_sender_is_allowed_by_its_address_or_its_exact_domain():
    allowed = {"scans@lakeside.example.com", "riverbend.example.org"}
    assert sender_allowed("scans@lakeside.example.com", allowed)
    assert sender_allowed("anyone@riverbend.example.org", allowed)
    assert not sender_allowed("billing@lakeside.example.com", allowed)
    assert not sender_allowed("scans@mail.riverbend.example.org", allowed)
    assert not sender_allowed(None, allowed)


def test_only_the_intake_domain_names_a_local_part():
    assert local_part_at("K3J8@Intake.Example.com", "intake.example.com") == "k3j8"
    assert local_part_at("k3j8@example.com", "intake.example.com") is None
    assert local_part_at("intake.example.com", "intake.example.com") is None


def test_a_probe_subject_reads_back_as_its_reference():
    reference = ProbeReference("3f1c2a9e-5b7d-4c11-9e2a-000000000001", "0123456789abcdef0123456789abcdef")
    assert probe_reference(f"Re: {probe_subject(reference)}") == reference
    assert probe_reference("Bodha intake test for the front desk") is None


@pytest.mark.parametrize(
    "stored",
    [
        {"version": 2},
        {"version": 1, "message_id": "a/b", "recipients": ["x@y.example"], "verdicts": {}},
        {"version": 1, "message_id": "m1", "received_at": "2026-11-28T10:00:00", "recipients": ["x@y.example"]},
        {"version": 1, "message_id": "m1", "received_at": "2026-11-28T10:00:00Z", "recipients": [], "verdicts": {}},
    ],
)
def test_an_envelope_of_another_shape_is_refused(stored):
    with pytest.raises(ValueError):
        read_envelope(json.dumps(stored).encode())


def _gate(**changes) -> Gate:
    return Gate(**{"current": True, "practice_open": True, "allowed_senders": {"lakeside.example.com"}, **changes})


def test_a_message_passes_only_every_check_in_order():
    assert refusal_of(_envelope(), SENDER, _gate()) is None
    assert refusal_of(_envelope(virus="FAIL"), SENDER, _gate(current=False)) == "retired_address"
    assert refusal_of(_envelope(virus="FAIL"), SENDER, _gate(practice_open=False)) == "practice_closed"
    assert refusal_of(_envelope(virus="FAIL", dmarc="FAIL"), SENDER, _gate()) == "failed_scan"
    assert refusal_of(_envelope(dmarc="GRAY"), SENDER, _gate()) == "not_authenticated"
    assert refusal_of(_envelope(), "someone@elsewhere.example", _gate()) == "sender_not_allowed"


def test_a_message_needs_a_note_among_at_most_fifty_files():
    note = Attachment("note.pdf", "application/pdf", NOTE_PDF)
    logo = Attachment("logo.png", "image/png", b"")
    assert files_refusal([logo]) == "no_pdf"
    assert files_refusal([note, *[logo] * 49]) is None
    assert files_refusal([note, *[logo] * 50]) == "too_many_files"


async def test_a_message_reads_the_same_in_its_own_process():
    message = _message()
    message.add_attachment(NOTE_PDF, maintype="application", subtype="pdf", filename="Visit é.pdf")
    raw = message.as_bytes()

    assert await documents.mail_head(raw) == read_head(raw)
    assert await documents.mail_files(raw) == read_attachments(raw)


def test_a_message_with_too_many_parts_or_endless_headers_is_not_read(monkeypatch):
    monkeypatch.setattr(mail_message, "MAX_MAIL_PARTS", 3)
    message = _message()
    message.add_attachment(NOTE_PDF, maintype="application", subtype="pdf", filename="1.pdf")
    assert len(read_attachments(message.as_bytes())) == 1
    message.add_attachment(NOTE_PDF, maintype="application", subtype="pdf", filename="2.pdf")
    with pytest.raises(ValueError, match="too many parts"):
        read_attachments(message.as_bytes())
    with pytest.raises(ValueError, match="too long"):
        read_head(b"X-Filler: x\r\n" * 30_000)


async def test_endless_headers_are_refused_as_an_unreadable_message():
    with pytest.raises(DocumentUnreadable):
        await documents.mail_head(b"X-Filler: x\r\n" * 30_000)
