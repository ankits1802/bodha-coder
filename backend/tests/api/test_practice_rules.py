from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditPracticeRule, AuditProjectRule, AuditRuleDraft, AuditRuleJob
from app.schedule import reevaluate_rules_once
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import PRACTICE_RULES, drafted_rule, practice_drafted, rules_path
from tests.builders import invite_member, practice_with_provider, sign_in

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
HIGH_VISITS = "Flag 99310 visits."
HIGH = [drafted_rule(0, "billed_code_in", codes=["99310"])]


async def _approved_practice_rule(harness, practice, text_model) -> str:
    [rule] = (await practice_drafted(harness, practice, text_model, HIGH_VISITS, rules=HIGH))["rules"]
    approved = await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text
    return rule["id"]


async def _project_rules(harness, practice, project: str) -> dict:
    listed = await harness.client.get(rules_path(project), headers=practice.admin)
    assert listed.status_code == 200, listed.text
    return listed.json()


async def _copy_of(harness, practice, project: str, practice_rule: str) -> dict | None:
    rules = (await _project_rules(harness, practice, project))["rules"]
    return next((rule for rule in rules if rule["practice_rule_id"] == practice_rule), None)


async def test_an_admin_drafts_practice_rules_that_keep_their_cost_and_a_coder_sees_them_without_changing_them(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Coder", email="coder@lakeside.example.com", role="coder")
    await invite_member(harness, practice, name="Bea Biller", email="biller@lakeside.example.com", role="biller")
    coder = await sign_in(harness.client, "coder@lakeside.example.com", secret_box=practice.secrets)
    biller = await sign_in(harness.client, "biller@lakeside.example.com", secret_box=practice.secrets)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")

    [rule] = (await practice_drafted(harness, practice, text_model, HIGH_VISITS, rules=HIGH))["rules"]
    seen = await harness.client.get(PRACTICE_RULES, headers=coder)

    assert (rule["kind"], rule["status"], rule["practice_rule_id"]) == ("billed_code_in", "proposed", None)
    assert seen.status_code == 200, seen.text
    assert ([item["id"] for item in seen.json()["rules"]], seen.json()["proposed"]) == ([rule["id"]], 1)
    async with SessionFactory() as db:
        [draft] = (await db.scalars(select(AuditRuleDraft))).all()
    assert (draft.practice_id, draft.project_id, draft.text) == (practice.id, None, HIGH_VISITS)
    assert (draft.input_tokens, draft.output_tokens, draft.model) == (100, 50, "fake-gemini")
    assert (await harness.client.get(PRACTICE_RULES, headers=biller)).status_code == 403
    assert (await harness.client.get(PRACTICE_RULES, headers=harbor.admin)).json()["rules"] == []
    for refused in (
        await harness.client.post(f"{PRACTICE_RULES}/draft", headers=coder, json={"text": HIGH_VISITS}),
        await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=coder),
        await harness.client.put(f"{PRACTICE_RULES}/{rule['id']}", headers=coder, json={"codes": ["99309"]}),
        await harness.client.delete(f"{PRACTICE_RULES}/{rule['id']}", headers=coder),
    ):
        assert refused.status_code == 403
    stranger = await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=harbor.admin)
    assert stranger.status_code == 404


async def test_a_new_project_starts_with_every_approved_practice_rule_checked_and_flags_its_notes(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    approved = await _approved_practice_rule(harness, practice, text_model)
    lower = [drafted_rule(0, "billed_code_in", codes=["99309"])]
    await practice_drafted(harness, practice, text_model, "Flag 99309 visits.", rules=lower)
    project = await project_id(harness, practice)

    high = await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, billed=NURSING_99309)
    listed = await _project_rules(harness, practice, project)

    [copy] = listed["rules"]
    assert (copy["practice_rule_id"], copy["status"], copy["params"]["codes"], copy["hits"]) == (
        approved,
        "approved",
        ["99310"],
        1,
    )
    assert (listed["approved"], listed["proposed"], listed["pending"]) == (1, 0, False)
    flagged = await harness.client.get(
        f"/api/audits/{project}/notes", headers=practice.admin, params={"rule": copy["id"]}
    )
    assert [item["id"] for item in flagged.json()["items"]] == [high]


async def test_approving_a_practice_rule_copies_it_into_open_projects_only_and_the_worker_rechecks_them(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    open_project, closed_project = await project_id(harness, practice), await project_id(harness, practice)
    high = await read_audit_note(harness, practice, icd_catalog, open_project, 1, billed=NURSING_99310)
    await harness.client.post(f"/api/audits/{closed_project}/close", headers=practice.admin)

    approved = await _approved_practice_rule(harness, practice, text_model)
    waiting = await _project_rules(harness, practice, open_project)

    assert (await harness.client.get(PRACTICE_RULES, headers=practice.admin)).json()["pending"] is True
    assert ([rule["status"] for rule in waiting["rules"]], waiting["pending"]) == (["approved"], True)
    assert waiting["rules"][0]["hits"] == 0
    assert (await _project_rules(harness, practice, closed_project))["rules"] == []
    assert await reevaluate_rules_once() == 1
    checked = await _project_rules(harness, practice, open_project)
    assert (checked["rules"][0]["hits"], checked["pending"]) == (1, False)
    copy = await _copy_of(harness, practice, open_project, approved)
    flagged = await harness.client.get(
        f"/api/audits/{open_project}/notes", headers=practice.admin, params={"rule": copy["id"]}
    )
    assert [item["id"] for item in flagged.json()["items"]] == [high]
    async with SessionFactory() as db:
        assert (await db.scalars(select(AuditRuleJob))).all() == []
    assert await reevaluate_rules_once() == 0


async def test_editing_and_removing_a_practice_rule_carries_into_open_projects_and_never_into_closed_ones(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    approved = await _approved_practice_rule(harness, practice, text_model)
    open_project, closed_project = await project_id(harness, practice), await project_id(harness, practice)
    await harness.client.post(f"/api/audits/{closed_project}/close", headers=practice.admin)

    edited = await harness.client.put(f"{PRACTICE_RULES}/{approved}", headers=practice.admin, json={"codes": ["99309"]})
    proposed_copy = await _copy_of(harness, practice, open_project, approved)
    await harness.client.post(f"{PRACTICE_RULES}/{approved}/approve", headers=practice.admin)
    approved_copy = await _copy_of(harness, practice, open_project, approved)
    removed = await harness.client.delete(f"{PRACTICE_RULES}/{approved}", headers=practice.admin)

    assert edited.status_code == 200, edited.text
    assert (proposed_copy["status"], proposed_copy["params"]["codes"]) == ("proposed", ["99309"])
    assert (approved_copy["status"], approved_copy["params"]["codes"]) == ("approved", ["99309"])
    assert (removed.status_code, removed.json()["rules"]) == (200, [])
    assert await _copy_of(harness, practice, open_project, approved) is None
    kept = await _copy_of(harness, practice, closed_project, approved)
    assert (kept["status"], kept["params"]["codes"]) == ("approved", ["99310"])
    async with SessionFactory() as db:
        copies = (await db.scalars(select(AuditProjectRule).where(AuditProjectRule.project_id == open_project))).all()
        source = await db.get_one(AuditPracticeRule, approved)
    assert [(copy.status, copy.practice_rule_id) for copy in copies] == [("removed", approved)]
    assert source.status == "removed"
