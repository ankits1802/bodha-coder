from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.db import SessionFactory
from app.services.service_tiers import TIER_CHANGED
from tests.builders import Harness, Practice, practice_with_provider, read_next_note, sign_in, upload_note

EVERY_CHECK = {"em": True, "icd": True, "cdi": True, "audit": True, "mips": True, "hcc": True}
CODING_ONLY = {"em": True, "icd": True, "cdi": False, "audit": True, "mips": False, "hcc": False}
PRACTICE_ZONE = ZoneInfo("America/Chicago")


async def _hq(harness: Harness, practice: Practice) -> dict[str, str]:
    return await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)


async def _set_tier(harness: Harness, headers: dict[str, str], practice: Practice, body: dict):
    return await harness.client.put(f"/api/hq/practices/{practice.id}/service-tier", headers=headers, json=body)


async def _save_checks(harness: Harness, practice: Practice, checks: dict[str, bool]):
    return await harness.client.put("/api/practice/checks", headers=practice.admin, json={"checks": checks})


async def _stored_checks(harness: Harness, practice: Practice) -> dict[str, bool]:
    return (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()["checks"]


async def _tier_trail(harness: Harness, hq: dict[str, str]) -> list[dict]:
    return (await harness.client.get("/api/hq/activity", headers=hq, params={"action": TIER_CHANGED})).json()["items"]


async def test_hq_lowers_the_tier_and_its_rate_with_a_record_and_the_checks_outside_it_switch_off(harness):
    practice = await practice_with_provider(harness)
    assert (await _save_checks(harness, practice, EVERY_CHECK)).status_code == 204
    hq = await _hq(harness, practice)

    lowered = await _set_tier(harness, hq, practice, {"tier": "coding", "rate_cents": 15})

    assert lowered.status_code == 204, lowered.text
    assert await _stored_checks(harness, practice) == CODING_ONLY
    [entry] = await _tier_trail(harness, hq)
    assert (entry["practice_id"], entry["detail"]) == (practice.id, "coding, 15 cents per chart")
    assert entry["changes"] == [
        {"field": "service_tier", "before": "complete", "after": "coding"},
        {"field": "chart_rate_cents", "before": None, "after": 15},
        {"field": "checks.cdi", "before": "on", "after": "off"},
        {"field": "checks.mips", "before": "on", "after": "off"},
        {"field": "checks.hcc", "before": "on", "after": "off"},
    ]


async def test_only_hq_sets_a_tier_and_only_a_known_tier_and_rate(harness):
    practice = await practice_with_provider(harness)
    hq = await _hq(harness, practice)

    by_admin = await _set_tier(harness, practice.admin, practice, {"tier": "coding"})
    unknown = await _set_tier(harness, hq, practice, {"tier": "gold"})
    too_dear = await _set_tier(harness, hq, practice, {"tier": "coding", "rate_cents": 10_001})
    negative = await _set_tier(harness, hq, practice, {"tier": "coding", "rate_cents": -1})

    assert [response.status_code for response in (by_admin, unknown, too_dear, negative)] == [403, 422, 422, 422]
    assert await _tier_trail(harness, hq) == []


async def test_a_practice_admin_cannot_switch_on_a_check_its_tier_leaves_out(harness):
    practice = await practice_with_provider(harness)
    assert (await _set_tier(harness, await _hq(harness, practice), practice, {"tier": "queries"})).status_code == 204

    refused = await _save_checks(harness, practice, {**EVERY_CHECK, "hcc": False})
    kept = await _save_checks(harness, practice, {**EVERY_CHECK, "mips": False, "hcc": False})

    assert (refused.status_code, refused.json()["message"]) == (403, "the queries service tier does not include: mips")
    assert kept.status_code == 204, kept.text
    assert await _stored_checks(harness, practice) == {**EVERY_CHECK, "mips": False, "hcc": False}


async def test_the_session_names_the_tier_what_it_includes_and_whether_the_practice_may_ask(harness):
    practice = await practice_with_provider(harness)
    assert (await _set_tier(harness, await _hq(harness, practice), practice, {"tier": "coding"})).status_code == 204

    summary = (await harness.client.get("/api/auth/me", headers=practice.admin)).json()["practice"]

    assert (summary["service_tier"], summary["can_ask_providers"]) == ("coding", False)
    assert summary["entitled_checks"] == CODING_ONLY
    assert summary["checks"] == CODING_ONLY
    assert (summary["check_tiers"]["cdi"], summary["check_tiers"]["hcc"]) == ("queries", "complete")


async def test_a_complete_tier_read_asks_for_every_section_switched_on(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await _save_checks(harness, practice, EVERY_CHECK)).status_code == 204
    assert (await upload_note(harness, practice)).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)

    assert reviewer.calls[0].sections == {"em", "diagnoses", "cdi", "audit", "mips", "hcc", "code_review"}


async def test_a_coding_tier_read_leaves_out_questions_measures_and_risk_adjustment(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await _save_checks(harness, practice, EVERY_CHECK)).status_code == 204
    assert (await _set_tier(harness, await _hq(harness, practice), practice, {"tier": "coding"})).status_code == 204
    assert (await upload_note(harness, practice)).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)

    assert reviewer.calls[0].sections == {"em", "diagnoses", "audit", "code_review"}


async def test_hq_and_the_plan_page_count_each_chart_read_this_month_once_at_the_rate(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    hq = await _hq(harness, practice)
    assert (await _set_tier(harness, hq, practice, {"tier": "queries", "rate_cents": 40})).status_code == 204
    assert (await upload_note(harness, practice)).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]
    changed = await harness.client.put(
        f"/api/notes/{note_id}/visit-type", headers=practice.admin, json={"visit_type": "New patient"}
    )
    assert changed.status_code == 200, changed.text
    await read_next_note(harness, icd_catalog)

    page = (await harness.client.get(f"/api/hq/practices/{practice.id}", headers=hq)).json()
    plan = (await harness.client.get("/api/plan", headers=practice.admin)).json()

    expected = {
        "tier": "queries",
        "rate_cents": 40,
        "default_rate_cents": 50,
        "custom_rate": True,
        "month": datetime.now(PRACTICE_ZONE).strftime("%Y-%m"),
        "charts": 1,
        "amount_cents": 40,
    }
    assert page["service"] == expected
    assert page["tier_rates"] == {"coding": 20, "queries": 50, "complete": 75}
    assert plan["service"] == expected


async def test_a_new_practice_starts_on_the_complete_tier_at_its_default_rate(harness):
    practice = await practice_with_provider(harness)

    service = (await harness.client.get("/api/plan", headers=practice.admin)).json()["service"]
    summary = (await harness.client.get("/api/auth/me", headers=practice.admin)).json()["practice"]

    assert (service["tier"], service["rate_cents"], service["custom_rate"]) == ("complete", 75, False)
    assert (service["charts"], service["amount_cents"]) == (0, 0)
    assert summary["can_ask_providers"] is True


async def test_existing_practices_start_on_the_complete_tier_with_no_rate_of_their_own():
    query = text(
        "SELECT column_name, column_default, is_nullable FROM information_schema.columns "
        "WHERE table_name = 'practices' AND column_name IN ('service_tier', 'chart_rate_cents') ORDER BY column_name"
    )
    async with SessionFactory() as db:
        rows = (await db.execute(query)).all()
    assert [tuple(row) for row in rows] == [
        ("chart_rate_cents", None, "YES"),
        ("service_tier", "'complete'::character varying", "NO"),
    ]
