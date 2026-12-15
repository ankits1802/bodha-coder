from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditRuleHit
from app.services.project_rules import PART_OF_COMBINED
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import audited, by_kind, drafted, drafted_rule, rules_path
from tests.builders import practice_with_provider

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
UNSIGNED = audited(("Practitioner signature with date", False), ("Plan with specific actions", True))
SIGNED = audited(("Practitioner signature with date", True))
PROGRESS = audited(("Plan (interventions, follow-up)", True))
UNSIGNED_HIGH = "Flag unsigned 99310 visits."
COMBINED = [
    drafted_rule(0, "billed_code_in", codes=["99310"]),
    drafted_rule(0, "required_element_absent", element="signature"),
    drafted_rule(0, "all_of", combines=[0, 1]),
]


async def _three_notes(harness, practice, icd_catalog, project: str) -> tuple[str, str, str]:
    unsigned_high = await read_audit_note(
        harness, practice, icd_catalog, project, 1, report=UNSIGNED, billed=NURSING_99310
    )
    signed_high = await read_audit_note(harness, practice, icd_catalog, project, 2, report=SIGNED, billed=NURSING_99310)
    unsigned_lower = await read_audit_note(
        harness, practice, icd_catalog, project, 3, report=UNSIGNED, billed=NURSING_99309
    )
    return unsigned_high, signed_high, unsigned_lower


async def _flagged(harness, practice, project: str, rule_id: str) -> list[str]:
    listed = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin, params={"rule": rule_id})
    return [item["id"] for item in listed.json()["items"]]


async def test_a_combined_rule_approved_alone_flags_only_notes_where_every_part_holds_and_its_parts_flag_nothing(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    unsigned_high, _, _ = await _three_notes(harness, practice, icd_catalog, project)
    combined = by_kind((await drafted(harness, practice, project, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"])

    approved = await harness.client.post(
        f"{rules_path(project)}/{combined['all_of']['id']}/approve", headers=practice.admin
    )

    assert approved.status_code == 200, approved.text
    views = by_kind(approved.json()["rules"])
    assert (views["all_of"]["status"], views["all_of"]["hits"]) == ("approved", 1)
    for part in ("billed_code_in", "required_element_absent"):
        assert (views[part]["status"], views[part]["hits"], views[part]["part_of"]) == (
            "proposed",
            0,
            [combined["all_of"]["id"]],
        )
    assert (approved.json()["approved"], approved.json()["proposed"]) == (1, 0)
    assert await _flagged(harness, practice, project, combined["all_of"]["id"]) == [unsigned_high]
    async with SessionFactory() as db:
        hits = (await db.execute(select(AuditRuleHit.rule_id, AuditRuleHit.note_id))).tuples().all()
    assert hits == [(combined["all_of"]["id"], unsigned_high)]


async def test_a_part_cannot_be_removed_while_its_combined_rule_stands(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    combined = by_kind((await drafted(harness, practice, project, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"])
    part = combined["billed_code_in"]["id"]

    refused = await harness.client.delete(f"{rules_path(project)}/{part}", headers=practice.admin)
    combination_gone = await harness.client.delete(
        f"{rules_path(project)}/{combined['all_of']['id']}", headers=practice.admin
    )
    part_gone = await harness.client.delete(f"{rules_path(project)}/{part}", headers=practice.admin)

    assert (refused.status_code, refused.json()["message"]) == (409, PART_OF_COMBINED)
    assert (combination_gone.status_code, part_gone.status_code) == (200, 200)
    assert [rule["kind"] for rule in part_gone.json()["rules"]] == ["required_element_absent"]


async def test_editing_a_part_carries_through_to_the_combined_rule_that_reads_it(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    _, _, unsigned_lower = await _three_notes(harness, practice, icd_catalog, project)
    combined = by_kind((await drafted(harness, practice, project, text_model, UNSIGNED_HIGH, rules=COMBINED))["rules"])
    await harness.client.post(f"{rules_path(project)}/{combined['all_of']['id']}/approve", headers=practice.admin)

    edited = await harness.client.put(
        f"{rules_path(project)}/{combined['billed_code_in']['id']}", headers=practice.admin, json={"codes": ["99309"]}
    )

    assert edited.status_code == 200, edited.text
    views = by_kind(edited.json()["rules"])
    assert (views["all_of"]["status"], views["all_of"]["hits"]) == ("approved", 1)
    assert await _flagged(harness, practice, project, combined["all_of"]["id"]) == [unsigned_lower]


async def test_a_closed_project_shows_its_rules_and_refuses_every_change(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    [rule] = (await drafted(harness, practice, project, text_model, "Flag 99310 visits.", rules=[COMBINED[0]]))["rules"]
    closed = await harness.client.post(f"/api/audits/{project}/close", headers=practice.admin)
    assert closed.status_code == 200, closed.text
    path = f"{rules_path(project)}/{rule['id']}"

    changes = [
        await harness.client.post(f"{path}/approve", headers=practice.admin),
        await harness.client.put(path, headers=practice.admin, json={"codes": ["99309"]}),
        await harness.client.delete(path, headers=practice.admin),
        await harness.client.post(f"{rules_path(project)}/draft", headers=practice.admin, json={"text": "Flag 99310."}),
    ]
    listed = await harness.client.get(rules_path(project), headers=practice.admin)

    assert [answer.status_code for answer in changes] == [409, 409, 409, 409]
    assert [(item["status"], item["params"]["codes"]) for item in listed.json()["rules"]] == [("proposed", ["99310"])]
    assert text_model.calls[1:] == []


async def test_a_voided_note_no_longer_counts_toward_a_rule(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    unsigned_high, signed_high, _ = await _three_notes(harness, practice, icd_catalog, project)
    [rule] = (await drafted(harness, practice, project, text_model, "Flag 99310 visits.", rules=[COMBINED[0]]))["rules"]
    await harness.client.post(f"{rules_path(project)}/{rule['id']}/approve", headers=practice.admin)

    voided = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [signed_high], "reason": "Uploaded twice"}
    )
    listed = await harness.client.get(rules_path(project), headers=practice.admin)

    assert voided.status_code == 200, voided.text
    assert listed.json()["rules"][0]["hits"] == 1
    assert await _flagged(harness, practice, project, rule["id"]) == [unsigned_high]


async def test_a_note_whose_audit_did_not_check_the_element_is_counted_as_not_checked_and_not_as_clear(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, project, 1, report=UNSIGNED, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, report=PROGRESS, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 3, report=SIGNED, billed=NURSING_99310)
    [rule] = (
        await drafted(harness, practice, project, text_model, "Flag notes missing a signature.", rules=[COMBINED[1]])
    )["rules"]

    approved = await harness.client.post(f"{rules_path(project)}/{rule['id']}/approve", headers=practice.admin)

    [view] = approved.json()["rules"]
    assert (view["hits"], view["unchecked"]) == (1, 1)
