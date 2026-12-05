from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import Activity, Note, Provider
from tests.api.billing_helpers import add_provider, practice_on_plan
from tests.builders import practice_with_provider, upload_note


async def active_by_name(harness, practice) -> dict[str, bool]:
    listed = await harness.client.get("/api/providers", headers=practice.admin)
    return {row["name"]: row["active"] for row in listed.json()}


async def actions(practice_id: str) -> list[str]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(Activity.action).where(Activity.practice_id == practice_id))
        return list(rows)


async def test_a_provider_added_by_mistake_leaves_the_list_and_frees_the_trial_seat_but_stays_on_record(harness):
    practice = await practice_on_plan(harness, "trial")
    first = await add_provider(harness, practice)
    assert (await add_provider(harness, practice)).status_code == 200
    assert (await add_provider(harness, practice)).status_code == 409
    removed = await harness.client.delete(f"/api/providers/{first.json()['id']}", headers=practice.admin)
    assert (removed.status_code, removed.json()) == (200, {"outcome": "removed"})
    assert len(await active_by_name(harness, practice)) == 1
    assert (await add_provider(harness, practice)).status_code == 200
    assert "provider removed" in await actions(practice.id)
    async with SessionFactory() as db:
        kept = await db.get(Provider, first.json()["id"])
    assert kept is not None and kept.removed_at is not None and not kept.active
    again = await harness.client.delete(f"/api/providers/{first.json()['id']}", headers=practice.admin)
    assert again.status_code == 404
    back = {"name": "Back", "credential": "MD", "email": "back@clinic.example.com"}
    edited = await harness.client.put(f"/api/providers/{first.json()['id']}", headers=practice.admin, json=back)
    assert edited.status_code == 404


async def test_a_provider_with_notes_is_made_inactive_and_the_notes_stay(harness):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    removed = await harness.client.delete(f"/api/providers/{practice.provider_id}", headers=practice.admin)
    assert removed.json() == {"outcome": "deactivated"}
    assert await active_by_name(harness, practice) == {"Elena Varga": False}
    async with SessionFactory() as db:
        kept = await db.scalar(select(func.count()).select_from(Note).where(Note.provider_id == practice.provider_id))
    assert kept == 1
    assert "provider made inactive" in await actions(practice.id)


async def test_only_an_admin_of_the_same_practice_removes_a_provider(harness):
    practice = await practice_with_provider(harness)
    other = await practice_with_provider(harness, name="Riverside", admin_email="admin@riverside.example.com")
    missing = await harness.client.delete(f"/api/providers/{practice.provider_id}", headers=other.admin)
    assert missing.status_code == 404
    assert await active_by_name(harness, practice) == {"Elena Varga": True}


async def test_removing_a_provider_with_notes_unmaps_their_intake_folder_and_logs_once(harness):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    intake = {
        "enabled": True,
        "prefix": "inbox",
        "provider_by_folder": {"varga": practice.provider_id},
        "place_code": "11",
        "visit_type": "Established patient",
    }
    assert (await harness.client.put("/api/practice/intake", headers=practice.admin, json=intake)).status_code == 200

    for _ in range(2):
        removed = await harness.client.delete(f"/api/providers/{practice.provider_id}", headers=practice.admin)
        assert removed.json() == {"outcome": "deactivated"}

    stored = (await harness.client.get("/api/practice/intake", headers=practice.admin)).json()
    assert stored["provider_by_folder"] == {}
    assert (await actions(practice.id)).count("provider made inactive") == 1
