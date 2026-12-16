from __future__ import annotations

import json

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity
from app.services.email_intake import poll_email_intake
from tests.api.email_intake_helpers import BASE, NOTE_NAME, NOW, PASSED, mail, reader, ready
from tests.builders import backdate_closure, practice_with_provider, sign_in
from tests.fakes import FakeListingStore, text_pdf

RETAINED = "ses-retained/"


def arrive_for(inbound: FakeListingStore, message_id: str, recipients: list[str], words: str) -> None:
    note = text_pdf(f"Elena Varga MD NPI 1234567893 Date of service 2026-11-20 {words}")
    inbound.objects[f"ses-inbound/{message_id}"] = mail(files=((note, NOTE_NAME),)).as_bytes()
    envelope = {
        "version": 1,
        "message_id": message_id,
        "received_at": "2026-11-27T14:59:00Z",
        "recipients": recipients,
        "verdicts": PASSED,
    }
    inbound.objects[f"ses-inbound/{message_id}.json"] = json.dumps(envelope).encode()


async def harbor_address(harness) -> str:
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    issued = await harness.client.post(f"{BASE}/address", headers=harbor.admin)
    assert issued.status_code == 200, issued.text
    allowed = await harness.client.post(
        f"{BASE}/senders", headers=harbor.admin, json={"sender": "Lakeside.example.com"}
    )
    assert allowed.status_code == 200, allowed.text
    return issued.json()["address"]


def kept_mail(harness) -> set[str]:
    return {key.removeprefix(RETAINED) for key in harness.store.objects if key.startswith(RETAINED)}


async def test_a_purge_deletes_the_emails_kept_only_for_that_practice(harness, intake_domain):
    lakeside, lakeside_address = await ready(harness)
    harbor = await harbor_address(harness)
    inbound = FakeListingStore()
    arrive_for(inbound, "m-lakeside", [lakeside_address], "Visit one")
    arrive_for(inbound, "m-shared", [lakeside_address, harbor], "Visit two")
    arrive_for(inbound, "m-harbor", [harbor], "Visit three")
    async with SessionFactory() as db:
        assert await poll_email_intake(db, harness.store, NOW, inbound=inbound, fields=reader()) == 3
    assert kept_mail(harness) == {"m-lakeside", "m-shared", "m-harbor"}
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=lakeside.secrets)
    path = f"/api/hq/practices/{lakeside.id}"
    await harness.client.patch(path, headers=hq, json={"status": "ended"})
    closed = await harness.client.post(f"{path}/close", headers=hq, json={"confirm_name": "Lakeside"})
    assert closed.status_code == 204, closed.text
    await backdate_closure(lakeside.id, 2558)

    purged = await harness.client.post(f"{path}/purge", headers=hq, json={"confirm_name": "Lakeside"})

    assert purged.status_code == 200, purged.text
    assert kept_mail(harness) == {"m-shared", "m-harbor"}
    async with SessionFactory() as db:
        detail = await db.scalar(
            select(Activity.detail).where(Activity.practice_id == lakeside.id, Activity.action == "practice purged")
        )
    assert "; 1 kept email removed; " in detail
