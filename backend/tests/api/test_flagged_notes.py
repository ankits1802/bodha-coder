from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import AccessLog
from tests.api.return_helpers import (
    CODER,
    FLAG,
    ask_for_addendum,
    compliance_member,
    flag,
    matching_report_with_critical_risk,
)
from tests.builders import invite_member, read_next_note, reviewed_note, sign_in, upload_note

SECOND = "2026-11-25 - PIKE JONAH - 99215 - Progress.pdf"


def _path(provider_id: str, month: str = "2026-11") -> str:
    return f"/api/compliance/providers/{provider_id}/flagged?month={month}"


async def _listed(practice_id: str) -> list[tuple[str, str | None]]:
    async with SessionFactory() as db:
        query = select(AccessLog.action, AccessLog.detail).where(
            AccessLog.practice_id == practice_id, AccessLog.action == "listed flagged notes"
        )
        return list((await db.execute(query)).tuples().all())


async def test_a_provider_s_flagged_notes_keep_the_recorded_reason_after_compliance_clears_the_flag(
    harness, icd_catalog
):
    practice, flagged_id = await reviewed_note(harness, icd_catalog)
    other = await upload_note(harness, practice, file_name=SECOND, body="Second synthetic visit note.")
    assert other.status_code == 200, other.text
    await read_next_note(harness, icd_catalog)
    await flag(harness, practice.admin, flagged_id)
    compliance = await compliance_member(harness, practice)
    asked = await ask_for_addendum(harness, compliance, flagged_id)
    assert asked.status_code == 200, asked.text

    listed = await harness.client.get(_path(practice.provider_id), headers=compliance)

    assert listed.status_code == 200, listed.text
    body = listed.json()
    expected = ("2026-11", practice.provider_id, "Elena Varga")
    assert (body["month"], body["provider_id"], body["provider_name"]) == expected
    [item] = body["items"]
    assert (item["id"], item["service_date"], item["flag_reason"], item["flagged_by_name"]) == (
        flagged_id,
        "2026-11-25",
        FLAG,
        "Practice Admin",
    )
    assert (item["status"], item["lane"], item["lane_reason"]) == ("ready", "provider", "waiting_on_provider")
    assert await _listed(practice.id) == [("listed flagged notes", "1 rows in 2026-11")]


async def test_only_notes_seen_in_the_chosen_month_are_listed(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await flag(harness, practice.admin, note_id)

    october = await harness.client.get(_path(practice.provider_id, "2026-10"), headers=practice.admin)

    assert october.status_code == 200, october.text
    assert october.json()["items"] == []


async def test_only_admins_and_compliance_see_flagged_notes_and_only_for_their_own_providers(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await flag(harness, practice.admin, note_id)
    await invite_member(harness, practice, **CODER)
    coder = await sign_in(harness.client, CODER["email"], secret_box=practice.secrets)

    refused = await harness.client.get(_path(practice.provider_id), headers=coder)
    unknown = await harness.client.get(_path("not-a-provider"), headers=practice.admin)
    malformed = await harness.client.get(_path(practice.provider_id, "November"), headers=practice.admin)

    assert refused.status_code == 403
    assert unknown.status_code == 404
    assert malformed.status_code == 422
    assert await _listed(practice.id) == []


async def test_a_note_with_a_critical_audit_risk_counts_as_high_risk_for_its_provider(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog, matching_report_with_critical_risk())

    response = await harness.client.get("/api/insights/providers?month=2026-11", headers=practice.admin)

    assert response.status_code == 200, response.text
    [row] = response.json()["providers"]
    assert (row["notes"], row["high_risk"], row["flagged"]) == (1, 1, 0)
