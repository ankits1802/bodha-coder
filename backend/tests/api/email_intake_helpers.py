from __future__ import annotations

import json
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Any

from app.adapters.file_readers import file_reader_model
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import PriceBook
from app.services.email_intake import poll_email_intake
from app.services.file_reads import FieldReader
from tests.builders import practice_with_provider
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel

DOMAIN = "intake.example.com"
BASE = "/api/practice/email-intake"
NOW = datetime(2026, 11, 27, 15, 0, tzinfo=UTC)
SENDER = "scans@lakeside.example.com"
NOTE_NAME = "2026-11-20 - REYES MARISOL - 99214 - Progress.pdf"
PAGE_ONE = text_pdf("Elena Varga MD NPI 1234567893 Date of service 2026-11-20 Follow-up of diabetes")
PASSED = {"spam": "PASS", "virus": "PASS", "spf": "PASS", "dkim": "PASS", "dmarc": "PASS"}
PROVIDER_SEEN = {"name": "Elena Varga", "npi": "1234567893", "quote": "Elena Varga MD NPI 1234567893"}


def seen(day: str = "2026-11-20", **more: Any) -> dict[str, Any]:
    return {
        "provider": PROVIDER_SEEN,
        "serviceDate": {"date": day, "quote": f"Date of service {day}"},
        "billedCodes": [{"code": "99214", "quote": "99214"}],
        **more,
    }


PLACED = seen()


def mail(*, sender: str = SENDER, subject: str = "Visit notes", files=((PAGE_ONE, NOTE_NAME),)) -> EmailMessage:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, "front-desk@lakeside.example.com", subject
    message.set_content("Notes for today.")
    for data, name in files:
        subtype = "pdf" if name.endswith(".pdf") else "octet-stream"
        message.add_attachment(data, maintype="application", subtype=subtype, filename=name)
    return message


def arrive(store: FakeListingStore, message_id: str, recipient: str, sent: EmailMessage, **verdicts: str) -> None:
    store.objects[f"ses-inbound/{message_id}"] = sent.as_bytes()
    envelope = {
        "version": 1,
        "message_id": message_id,
        "received_at": "2026-11-27T14:59:00Z",
        "recipients": [recipient],
        "verdicts": {**PASSED, **verdicts},
    }
    store.objects[f"ses-inbound/{message_id}.json"] = json.dumps(envelope).encode()


def reader(model: FakeFileModel | None = None) -> FieldReader:
    chosen = model if model is not None else FakeFileModel({NOTE_NAME: PLACED})
    return FieldReader(chosen, PriceBook(get_settings().model_prices), file_reader_model(get_settings()))


async def poll(store: FakeListingStore, model: FakeFileModel | None = None) -> int:
    async with SessionFactory() as db:
        return await poll_email_intake(db, store, NOW, fields=reader(model))


async def ready(harness, *, sender: str = "Lakeside.example.com"):
    practice = await practice_with_provider(harness)
    issued = await harness.client.post(f"{BASE}/address", headers=practice.admin)
    assert issued.status_code == 200, issued.text
    allowed = await harness.client.post(f"{BASE}/senders", headers=practice.admin, json={"sender": sender})
    assert allowed.status_code == 200, allowed.text
    return practice, issued.json()["address"]


async def messages(harness, practice) -> list[dict]:
    response = await harness.client.get(f"{BASE}/messages", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()["items"]
