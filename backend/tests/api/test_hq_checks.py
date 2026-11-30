from app.services.hq_checks import CHECKS_SET_BY_HQ
from tests.builders import Harness, Practice, practice_with_provider, sign_in

EVERY_CHECK = {"em": True, "icd": True, "cdi": True, "audit": True, "mips": True, "hcc": True}
NO_MEASURES = {**EVERY_CHECK, "mips": False, "hcc": False}


async def _hq(harness: Harness, practice: Practice) -> dict[str, str]:
    return await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)


async def _set_checks(harness: Harness, headers: dict[str, str], practice: Practice, checks: dict[str, bool]):
    return await harness.client.put(f"/api/hq/practices/{practice.id}/checks", headers=headers, json={"checks": checks})


async def _page(harness: Harness, hq: dict[str, str], practice: Practice) -> dict:
    return (await harness.client.get(f"/api/hq/practices/{practice.id}", headers=hq)).json()


async def test_hq_switches_a_practice_s_checks_and_each_change_is_recorded(harness):
    practice = await practice_with_provider(harness)
    hq = await _hq(harness, practice)
    assert (await _set_checks(harness, hq, practice, EVERY_CHECK)).status_code == 204

    switched = await _set_checks(harness, hq, practice, NO_MEASURES)

    assert switched.status_code == 204, switched.text
    page = await _page(harness, hq, practice)
    assert page["checks"] == NO_MEASURES
    assert page["entitled_checks"] == EVERY_CHECK
    assert page["check_tiers"] == {
        "em": "coding",
        "icd": "coding",
        "audit": "coding",
        "cdi": "queries",
        "mips": "complete",
        "hcc": "complete",
    }
    trail = (await harness.client.get("/api/hq/activity", headers=hq, params={"action": CHECKS_SET_BY_HQ})).json()
    latest = next(item for item in trail["items"] if item["detail"] == "em, icd, cdi, audit")
    assert latest["practice_id"] == practice.id
    assert latest["changes"] == [
        {"field": "checks.mips", "before": "on", "after": "off"},
        {"field": "checks.hcc", "before": "on", "after": "off"},
    ]
    stored = (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()["checks"]
    assert stored == NO_MEASURES


async def test_hq_cannot_switch_on_a_check_outside_the_tier_or_risk_adjustment_without_diagnoses(harness):
    practice = await practice_with_provider(harness)
    hq = await _hq(harness, practice)
    lowered = await harness.client.put(
        f"/api/hq/practices/{practice.id}/service-tier", headers=hq, json={"tier": "coding", "rate_cents": None}
    )
    assert lowered.status_code == 204, lowered.text

    outside = await _set_checks(harness, hq, practice, EVERY_CHECK)
    lost = await _set_checks(harness, hq, practice, {**NO_MEASURES, "icd": False, "cdi": False, "hcc": True})

    assert outside.status_code == 403
    assert lost.status_code == 422
    assert (await _page(harness, hq, practice))["entitled_checks"]["mips"] is False


async def test_only_hq_switches_another_practice_s_checks(harness):
    practice = await practice_with_provider(harness)

    refused = await _set_checks(harness, practice.admin, practice, NO_MEASURES)

    assert refused.status_code == 403
