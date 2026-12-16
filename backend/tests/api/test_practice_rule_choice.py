from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditRuleHit
from app.services.project_rules import NOT_A_COPY, NOT_IN_FORCE, PRACTICE_COPY
from app.services.rule_lifecycle import NOT_COMBINABLE
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import (
    PRACTICE_RULES,
    ROS_QUESTION,
    asked,
    audited,
    drafted,
    drafted_rule,
    practice_drafted,
    rules_beside,
    rules_path,
)
from tests.builders import practice_with_provider

NURSING_99310 = "99310, I10"
UNSIGNED_REQUEST = "Flag unsigned notes."
UNSIGNED_RULE = drafted_rule("required_element_absent", UNSIGNED_REQUEST, element="signature")
UNSIGNED = audited(("Practitioner signature with date", False))
SIGNATURE = {"element": "signature"}
ROS_REQUEST = "Flag 99310 visits whose review of systems is not system by system."
ROS_RULE = asked(ROS_QUESTION, ROS_REQUEST, ["99310"])


async def _approved_signature_rule(harness, practice, text_model) -> str:
    rules = [UNSIGNED_RULE]
    [rule] = (await practice_drafted(harness, practice, text_model, UNSIGNED_REQUEST, rules=rules))["rules"]
    approved = await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text
    return rule["id"]


async def _listed(harness, practice, project: str) -> dict:
    listed = await harness.client.get(rules_path(project), headers=practice.admin)
    assert listed.status_code == 200, listed.text
    return listed.json()


async def _choose(harness, practice, project: str, rule_id: str, choice: str):
    return await harness.client.post(f"{rules_path(project)}/{rule_id}/{choice}", headers=practice.admin)


async def _hit_rules() -> set[str]:
    async with SessionFactory() as db:
        return set((await db.scalars(select(AuditRuleHit.rule_id))).all())


async def test_unchecking_a_practice_rule_takes_it_out_of_one_audit_until_it_is_checked_again(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    rule = await _approved_signature_rule(harness, practice, text_model)
    first, second = await project_id(harness, practice), await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, first, 1, report=UNSIGNED, billed=NURSING_99310)
    [copy] = (await _listed(harness, practice, first))["rules"]

    unchecked = await _choose(harness, practice, first, copy["id"], "exclude")

    assert unchecked.status_code == 200, unchecked.text
    assert (unchecked.json()["rules"][0]["status"], unchecked.json()["rules"][0]["hits"]) == ("excluded", 0)
    assert unchecked.json()["approved"] == 0
    assert copy["id"] not in await _hit_rules()
    assert [item["status"] for item in (await _listed(harness, practice, second))["rules"]] == ["approved"]
    for refused in (
        await harness.client.post(f"{rules_path(first)}/{copy['id']}/approve", headers=practice.admin),
        await harness.client.put(f"{rules_path(first)}/{copy['id']}", headers=practice.admin, json=SIGNATURE),
        await harness.client.delete(f"{rules_path(first)}/{copy['id']}", headers=practice.admin),
    ):
        assert (refused.status_code, refused.json()["message"]) == (409, PRACTICE_COPY)
    await harness.client.put(f"{PRACTICE_RULES}/{rule}", headers=practice.admin, json=SIGNATURE)
    await harness.client.post(f"{PRACTICE_RULES}/{rule}/approve", headers=practice.admin)
    assert (await _listed(harness, practice, first))["rules"][0]["status"] == "excluded"
    checked = await _choose(harness, practice, first, copy["id"], "include")
    assert (checked.json()["rules"][0]["status"], checked.json()["rules"][0]["hits"]) == ("approved", 1)
    assert copy["id"] in await _hit_rules()


async def test_only_a_practice_rule_can_be_unchecked_and_only_while_the_practice_approves_it(harness, text_model):
    practice = await practice_with_provider(harness)
    rule = await _approved_signature_rule(harness, practice, text_model)
    project = await project_id(harness, practice)
    [copy] = (await _listed(harness, practice, project))["rules"]
    [own] = (await drafted(harness, practice, project, text_model, ROS_REQUEST, rules=[ROS_RULE]))["rules"]
    await harness.client.put(f"{PRACTICE_RULES}/{rule}", headers=practice.admin, json=SIGNATURE)

    not_a_copy = await _choose(harness, practice, project, own["id"], "exclude")
    not_in_force = await _choose(harness, practice, project, copy["id"], "exclude")

    assert (not_a_copy.status_code, not_a_copy.json()["message"]) == (409, NOT_A_COPY)
    assert (not_in_force.status_code, not_in_force.json()["message"]) == (409, NOT_IN_FORCE)
    listed = await _listed(harness, practice, project)
    assert (listed["proposed"], [item["practice_rule_id"] for item in listed["rules"]]) == (1, [rule, None])


async def test_an_existing_combined_rule_of_this_audit_cannot_join_a_practice_rule(harness, text_model):
    practice = await practice_with_provider(harness)
    await _approved_signature_rule(harness, practice, text_model)
    project = await project_id(harness, practice)
    [copy] = (await _listed(harness, practice, project))["rules"]
    [own] = (await drafted(harness, practice, project, text_model, ROS_REQUEST, rules=[ROS_RULE]))["rules"]
    [billed] = await rules_beside(own["id"], [("billed_code_in", {"codes": ["99310"]})])
    [combined] = await rules_beside(own["id"], [("all_of", {"rule_ids": [own["id"], billed]})])

    joined = await harness.client.put(
        f"{rules_path(project)}/{combined}", headers=practice.admin, json={"rule_ids": [own["id"], copy["id"]]}
    )

    assert (joined.status_code, joined.json()["message"]) == (422, NOT_COMBINABLE)
