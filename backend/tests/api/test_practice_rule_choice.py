from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditRuleHit
from app.services.project_rules import NOT_A_COPY, PART_OF_CHECKED, PARTS_UNCHECKED, PRACTICE_COPY
from app.services.rule_lifecycle import NOT_COMBINABLE
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import PRACTICE_RULES, by_kind, drafted, drafted_rule, practice_drafted, rules_path
from tests.builders import practice_with_provider

NURSING_99310 = "99310, I10"
HIGH_VISITS, UNSIGNED_HIGH = "Flag 99310 visits.", "Flag unsigned 99310 visits."
HIGH = [drafted_rule(0, "billed_code_in", codes=["99310"])]
COMBINED = [
    drafted_rule(0, "billed_code_in", codes=["99310"]),
    drafted_rule(0, "required_element_absent", element="signature"),
    drafted_rule(0, "all_of", combines=[0, 1]),
]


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
    [rule] = (await practice_drafted(harness, practice, text_model, HIGH_VISITS, rules=HIGH))["rules"]
    await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    first, second = await project_id(harness, practice), await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, first, 1, billed=NURSING_99310)
    [copy] = (await _listed(harness, practice, first))["rules"]

    unchecked = await _choose(harness, practice, first, copy["id"], "exclude")

    assert unchecked.status_code == 200, unchecked.text
    assert (unchecked.json()["rules"][0]["status"], unchecked.json()["rules"][0]["hits"]) == ("excluded", 0)
    assert unchecked.json()["approved"] == 0
    assert copy["id"] not in await _hit_rules()
    assert [item["status"] for item in (await _listed(harness, practice, second))["rules"]] == ["approved"]
    for refused in (
        await harness.client.post(f"{rules_path(first)}/{copy['id']}/approve", headers=practice.admin),
        await harness.client.put(
            f"{rules_path(first)}/{copy['id']}", headers=practice.admin, json={"codes": ["99309"]}
        ),
        await harness.client.delete(f"{rules_path(first)}/{copy['id']}", headers=practice.admin),
    ):
        assert (refused.status_code, refused.json()["message"]) == (409, PRACTICE_COPY)
    await harness.client.put(f"{PRACTICE_RULES}/{rule['id']}", headers=practice.admin, json={"codes": ["99310"]})
    await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    assert (await _listed(harness, practice, first))["rules"][0]["status"] == "excluded"
    checked = await _choose(harness, practice, first, copy["id"], "include")
    assert (checked.json()["rules"][0]["status"], checked.json()["rules"][0]["hits"]) == ("approved", 1)
    assert copy["id"] in await _hit_rules()


async def test_only_a_practice_rule_can_be_unchecked_and_only_while_the_practice_approves_it(harness, text_model):
    practice = await practice_with_provider(harness)
    [rule] = (await practice_drafted(harness, practice, text_model, HIGH_VISITS, rules=HIGH))["rules"]
    await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    project = await project_id(harness, practice)
    [copy] = (await _listed(harness, practice, project))["rules"]
    other = [drafted_rule(0, "billed_code_in", codes=["99309"])]
    [own] = (await drafted(harness, practice, project, text_model, "Flag 99309 visits.", rules=other))["rules"]
    await harness.client.put(f"{PRACTICE_RULES}/{rule['id']}", headers=practice.admin, json={"codes": ["99309"]})

    not_a_copy = await _choose(harness, practice, project, own["id"], "exclude")
    not_in_force = await _choose(harness, practice, project, copy["id"], "exclude")

    assert (not_a_copy.status_code, not_a_copy.json()["message"]) == (409, NOT_A_COPY)
    assert not_in_force.status_code == 409
    listed = await _listed(harness, practice, project)
    assert (listed["proposed"], [item["practice_rule_id"] for item in listed["rules"]]) == (1, [rule["id"], None])


async def test_a_practice_combination_is_copied_with_its_parts_and_points_at_the_copies(harness, text_model):
    practice = await practice_with_provider(harness)
    drafted_rules = (await practice_drafted(harness, practice, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"]
    combined = by_kind(drafted_rules)
    await harness.client.post(f"{PRACTICE_RULES}/{combined['all_of']['id']}/approve", headers=practice.admin)
    project = await project_id(harness, practice)

    copies = by_kind((await _listed(harness, practice, project))["rules"])

    parts = [copies["billed_code_in"]["id"], copies["required_element_absent"]["id"]]
    assert copies["all_of"]["params"]["rule_ids"] == parts
    assert [copies[kind]["status"] for kind in ("all_of", "billed_code_in", "required_element_absent")] == [
        "approved",
        "proposed",
        "proposed",
    ]
    assert {copies[kind]["practice_rule_id"] for kind in copies} == {rule["id"] for rule in drafted_rules}
    assert set(parts).isdisjoint(rule["id"] for rule in drafted_rules)


async def test_a_part_of_a_checked_combination_stays_checked_until_the_combination_is_unchecked(harness, text_model):
    practice = await practice_with_provider(harness)
    combined = by_kind((await practice_drafted(harness, practice, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"])
    for kind in ("billed_code_in", "all_of"):
        await harness.client.post(f"{PRACTICE_RULES}/{combined[kind]['id']}/approve", headers=practice.admin)
    project = await project_id(harness, practice)
    copies = by_kind((await _listed(harness, practice, project))["rules"])
    part, whole = copies["billed_code_in"]["id"], copies["all_of"]["id"]

    part_first = await _choose(harness, practice, project, part, "exclude")
    whole_out = await _choose(harness, practice, project, whole, "exclude")
    part_out = await _choose(harness, practice, project, part, "exclude")
    whole_first = await _choose(harness, practice, project, whole, "include")
    part_back = await _choose(harness, practice, project, part, "include")
    whole_back = await _choose(harness, practice, project, whole, "include")

    assert (part_first.status_code, part_first.json()["message"]) == (409, PART_OF_CHECKED)
    assert (whole_out.status_code, part_out.status_code) == (200, 200)
    assert (whole_first.status_code, whole_first.json()["message"]) == (409, PARTS_UNCHECKED)
    assert (part_back.status_code, whole_back.status_code) == (200, 200)
    statuses = {rule["id"]: rule["status"] for rule in whole_back.json()["rules"]}
    assert (statuses[part], statuses[whole]) == ("approved", "approved")


async def test_a_combination_of_this_audit_cannot_join_a_practice_rule(harness, text_model):
    practice = await practice_with_provider(harness)
    [rule] = (await practice_drafted(harness, practice, text_model, HIGH_VISITS, rules=HIGH))["rules"]
    await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    project = await project_id(harness, practice)
    [copy] = (await _listed(harness, practice, project))["rules"]
    own = by_kind((await drafted(harness, practice, project, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"])

    joined = await harness.client.put(
        f"{rules_path(project)}/{own['all_of']['id']}",
        headers=practice.admin,
        json={"rule_ids": [own["required_element_absent"]["id"], copy["id"]]},
    )

    assert (joined.status_code, joined.json()["message"]) == (422, NOT_COMBINABLE)
