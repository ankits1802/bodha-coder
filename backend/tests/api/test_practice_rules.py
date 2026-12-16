from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditPracticeRule, AuditProjectRule, AuditRuleDraft, AuditRuleJob
from app.schedule import reevaluate_rules_once
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import (
    EXAM_QUESTION,
    PRACTICE_RULES,
    ROS_QUESTION,
    SYSTEM_WISE,
    answering,
    asked,
    audited,
    drafted_rule,
    practice_drafted,
    rules_path,
)
from tests.builders import invite_member, practice_with_provider, sign_in

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
ROS_REQUEST = "Flag 99310 visits whose review of systems is not system by system."
ROS_RULE = asked(ROS_QUESTION, ROS_REQUEST, ["99310"])
UNSIGNED_REQUEST = "Flag unsigned notes."
UNSIGNED_RULE = drafted_rule("required_element_absent", UNSIGNED_REQUEST, element="signature")
UNSIGNED = audited(("Practitioner signature with date", False))
CALLS = "Note how often the patient called between visits."
LOWER_SCOPE = {"question": ROS_QUESTION, "codes": ["99309"]}


async def _practice_rule(harness, practice, text_model, text: str, rule: dict) -> dict:
    [drafted] = (await practice_drafted(harness, practice, text_model, text, rules=[rule]))["rules"]
    return drafted


async def _approve(harness, practice, rule_id: str) -> None:
    approved = await harness.client.post(f"{PRACTICE_RULES}/{rule_id}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text


async def _project_rules(harness, practice, project: str) -> dict:
    listed = await harness.client.get(rules_path(project), headers=practice.admin)
    assert listed.status_code == 200, listed.text
    return listed.json()


async def _copy_of(harness, practice, project: str, practice_rule: str) -> dict | None:
    rules = (await _project_rules(harness, practice, project))["rules"]
    return next((rule for rule in rules if rule["practice_rule_id"] == practice_rule), None)


async def _flagged(harness, practice, project: str, rule_id: str) -> list[str]:
    listed = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin, params={"rule": rule_id})
    return [item["id"] for item in listed.json()["items"]]


async def test_an_admin_drafts_practice_questions_that_keep_their_cost_and_a_coder_sees_them_without_changing_them(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Coder", email="coder@lakeside.example.com", role="coder")
    await invite_member(harness, practice, name="Bea Biller", email="biller@lakeside.example.com", role="biller")
    coder = await sign_in(harness.client, "coder@lakeside.example.com", secret_box=practice.secrets)
    biller = await sign_in(harness.client, "biller@lakeside.example.com", secret_box=practice.secrets)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")

    rule = await _practice_rule(harness, practice, text_model, ROS_REQUEST, ROS_RULE)
    seen = await harness.client.get(PRACTICE_RULES, headers=coder)

    assert (rule["kind"], rule["params"]["question"], rule["params"]["codes"], rule["status"]) == (
        "custom",
        ROS_QUESTION,
        ["99310"],
        "proposed",
    )
    assert (rule["source"], rule["practice_rule_id"]) == (ROS_REQUEST, None)
    assert seen.status_code == 200, seen.text
    assert ([item["id"] for item in seen.json()["rules"]], seen.json()["proposed"]) == ([rule["id"]], 1)
    async with SessionFactory() as db:
        [draft] = (await db.scalars(select(AuditRuleDraft))).all()
    assert (draft.practice_id, draft.project_id, draft.text) == (practice.id, None, ROS_REQUEST)
    assert (draft.input_tokens, draft.output_tokens, draft.model) == (100, 50, "fake-gemini")
    assert (await harness.client.get(PRACTICE_RULES, headers=biller)).status_code == 403
    assert (await harness.client.get(PRACTICE_RULES, headers=harbor.admin)).json()["rules"] == []
    for refused in (
        await harness.client.post(f"{PRACTICE_RULES}/draft", headers=coder, json={"text": ROS_REQUEST}),
        await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=coder),
        await harness.client.put(f"{PRACTICE_RULES}/{rule['id']}", headers=coder, json=LOWER_SCOPE),
        await harness.client.delete(f"{PRACTICE_RULES}/{rule['id']}", headers=coder),
    ):
        assert refused.status_code == 403
    stranger = await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=harbor.admin)
    assert stranger.status_code == 404


async def test_a_practice_draft_proposes_questions_with_and_without_codes_and_element_rules_and_names_the_rest(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    text = f"{ROS_REQUEST} {SYSTEM_WISE}. {UNSIGNED_REQUEST} {CALLS}"
    rules = [ROS_RULE, asked(EXAM_QUESTION, SYSTEM_WISE), UNSIGNED_RULE]
    outside = [{"source": CALLS, "reason": "outside_records"}]

    drafted = await practice_drafted(harness, practice, text_model, text, rules=rules, unmapped=outside)

    assert [
        (rule["kind"], rule["params"].get("question"), rule["params"].get("codes"), rule["params"].get("element"))
        for rule in drafted["rules"]
    ] == [
        ("custom", ROS_QUESTION, ["99310"], None),
        ("custom", EXAM_QUESTION, [], None),
        ("required_element_absent", None, None, "signature"),
    ]
    assert [rule["source"] for rule in drafted["rules"]] == [ROS_REQUEST, SYSTEM_WISE, UNSIGNED_REQUEST]
    assert drafted["unmapped"] == [{"text": CALLS, "reason": "outside_records"}]


async def test_a_new_project_starts_with_every_approved_practice_rule_checked_and_its_question_flags_answered_notes(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    answers = answering(monkeypatch)
    approved = await _practice_rule(harness, practice, text_model, ROS_REQUEST, ROS_RULE)
    await _approve(harness, practice, approved["id"])
    await _practice_rule(harness, practice, text_model, UNSIGNED_REQUEST, UNSIGNED_RULE)
    project = await project_id(harness, practice)
    copy = await _copy_of(harness, practice, project, approved["id"])
    answers.every[copy["id"]] = "flagged"

    high = await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, billed=NURSING_99309)
    listed = await _project_rules(harness, practice, project)

    [copy] = listed["rules"]
    assert (copy["practice_rule_id"], copy["status"], copy["kind"], copy["params"]["question"]) == (
        approved["id"],
        "approved",
        "custom",
        ROS_QUESTION,
    )
    assert (copy["params"]["codes"], copy["hits"], copy["unchecked"]) == (["99310"], 1, 0)
    assert (listed["approved"], listed["proposed"], listed["pending"]) == (1, 0, False)
    assert await _flagged(harness, practice, project, copy["id"]) == [high]


async def test_approving_practice_rules_copies_them_into_open_projects_only_and_a_new_question_waits_unchecked(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    open_project, closed_project = await project_id(harness, practice), await project_id(harness, practice)
    unsigned = await read_audit_note(
        harness, practice, icd_catalog, open_project, 1, report=UNSIGNED, billed=NURSING_99310
    )
    await harness.client.post(f"/api/audits/{closed_project}/close", headers=practice.admin)

    signature = await _practice_rule(harness, practice, text_model, UNSIGNED_REQUEST, UNSIGNED_RULE)
    question = await _practice_rule(harness, practice, text_model, ROS_REQUEST, ROS_RULE)
    for rule in (signature, question):
        await _approve(harness, practice, rule["id"])
    waiting = await _project_rules(harness, practice, open_project)

    assert (await harness.client.get(PRACTICE_RULES, headers=practice.admin)).json()["pending"] is True
    assert ([rule["status"] for rule in waiting["rules"]], waiting["pending"]) == (["approved", "approved"], True)
    assert [rule["hits"] for rule in waiting["rules"]] == [0, 0]
    assert (await _project_rules(harness, practice, closed_project))["rules"] == []
    assert await reevaluate_rules_once() == 1
    checked = await _project_rules(harness, practice, open_project)
    assert checked["pending"] is False
    assert [(rule["practice_rule_id"], rule["hits"], rule["unchecked"]) for rule in checked["rules"]] == [
        (signature["id"], 1, 0),
        (question["id"], 0, 1),
    ]
    copy = await _copy_of(harness, practice, open_project, signature["id"])
    assert await _flagged(harness, practice, open_project, copy["id"]) == [unsigned]
    async with SessionFactory() as db:
        assert (await db.scalars(select(AuditRuleJob))).all() == []
    assert await reevaluate_rules_once() == 0


async def test_editing_and_removing_a_practice_rule_carries_into_open_projects_and_never_into_closed_ones(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    approved = (await _practice_rule(harness, practice, text_model, ROS_REQUEST, ROS_RULE))["id"]
    await _approve(harness, practice, approved)
    open_project, closed_project = await project_id(harness, practice), await project_id(harness, practice)
    await harness.client.post(f"/api/audits/{closed_project}/close", headers=practice.admin)

    edited = await harness.client.put(f"{PRACTICE_RULES}/{approved}", headers=practice.admin, json=LOWER_SCOPE)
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
    assert (kept["status"], kept["params"]["question"]) == ("approved", ROS_QUESTION)
    assert kept["params"]["codes"] == ["99310"]
    async with SessionFactory() as db:
        copies = (await db.scalars(select(AuditProjectRule).where(AuditProjectRule.project_id == open_project))).all()
        source = await db.get_one(AuditPracticeRule, approved)
    assert [(copy.status, copy.practice_rule_id) for copy in copies] == [("removed", approved)]
    assert source.status == "removed"
