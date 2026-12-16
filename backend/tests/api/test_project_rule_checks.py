from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models.quality import AuditRuleHit
from app.services.project_rules import PART_OF_COMBINED
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import (
    ROS_QUESTION,
    answering,
    asked,
    audited,
    by_kind,
    drafted,
    drafted_rule,
    rules_beside,
    rules_path,
)
from tests.builders import practice_with_provider

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
UNSIGNED = audited(("Practitioner signature with date", False), ("Plan with specific actions", True))
SIGNED = audited(("Practitioner signature with date", True))
PROGRESS = audited(("Plan (interventions, follow-up)", True))
UNSIGNED_HIGH = "Flag unsigned 99310 visits."
UNSIGNED_RULE = drafted_rule("required_element_absent", UNSIGNED_HIGH, element="signature")
ROS_REQUEST = "Flag 99310 visits whose review of systems is not system by system."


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


async def _legacy_combined(harness, practice, project: str, model) -> dict[str, str]:
    [signature] = (await drafted(harness, practice, project, model, UNSIGNED_HIGH, rules=[UNSIGNED_RULE]))["rules"]
    [billed] = await rules_beside(signature["id"], [("billed_code_in", {"codes": ["99310"]})])
    [combined] = await rules_beside(signature["id"], [("all_of", {"rule_ids": [signature["id"], billed]})])
    return {"required_element_absent": signature["id"], "billed_code_in": billed, "all_of": combined}


async def _question(harness, practice, project: str, model, codes: list[str]) -> str:
    rules = [asked(ROS_QUESTION, ROS_REQUEST, codes)]
    [rule] = (await drafted(harness, practice, project, model, ROS_REQUEST, rules=rules))["rules"]
    return rule["id"]


async def test_an_existing_combined_rule_approved_alone_flags_only_notes_where_every_part_holds(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    unsigned_high, _, _ = await _three_notes(harness, practice, icd_catalog, project)
    combined = await _legacy_combined(harness, practice, project, text_model)

    approved = await harness.client.post(f"{rules_path(project)}/{combined['all_of']}/approve", headers=practice.admin)

    assert approved.status_code == 200, approved.text
    views = by_kind(approved.json()["rules"])
    assert (views["all_of"]["status"], views["all_of"]["hits"]) == ("approved", 1)
    for part in ("billed_code_in", "required_element_absent"):
        assert (views[part]["status"], views[part]["hits"], views[part]["part_of"]) == (
            "proposed",
            0,
            [combined["all_of"]],
        )
    assert await _flagged(harness, practice, project, combined["all_of"]) == [unsigned_high]
    async with SessionFactory() as db:
        hits = (await db.execute(select(AuditRuleHit.rule_id, AuditRuleHit.note_id))).tuples().all()
    assert hits == [(combined["all_of"], unsigned_high)]


async def test_a_part_cannot_be_removed_while_its_combined_rule_stands(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    combined = await _legacy_combined(harness, practice, project, text_model)
    part = combined["billed_code_in"]

    refused = await harness.client.delete(f"{rules_path(project)}/{part}", headers=practice.admin)
    combination_gone = await harness.client.delete(
        f"{rules_path(project)}/{combined['all_of']}", headers=practice.admin
    )
    part_gone = await harness.client.delete(f"{rules_path(project)}/{part}", headers=practice.admin)

    assert (refused.status_code, refused.json()["message"]) == (409, PART_OF_COMBINED)
    assert (combination_gone.status_code, part_gone.status_code) == (200, 200)
    assert [rule["kind"] for rule in part_gone.json()["rules"]] == ["required_element_absent"]


async def test_editing_a_part_carries_through_to_the_combined_rule_that_reads_it(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    _, _, unsigned_lower = await _three_notes(harness, practice, icd_catalog, project)
    combined = await _legacy_combined(harness, practice, project, text_model)
    await harness.client.post(f"{rules_path(project)}/{combined['all_of']}/approve", headers=practice.admin)

    edited = await harness.client.put(
        f"{rules_path(project)}/{combined['billed_code_in']}", headers=practice.admin, json={"codes": ["99309"]}
    )

    assert edited.status_code == 200, edited.text
    views = by_kind(edited.json()["rules"])
    assert (views["all_of"]["status"], views["all_of"]["hits"]) == ("approved", 1)
    assert await _flagged(harness, practice, project, combined["all_of"]) == [unsigned_lower]


async def test_a_closed_project_shows_its_rules_and_refuses_every_change(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    rule = await _question(harness, practice, project, text_model, ["99310"])
    closed = await harness.client.post(f"/api/audits/{project}/close", headers=practice.admin)
    assert closed.status_code == 200, closed.text
    path = f"{rules_path(project)}/{rule}"

    changes = [
        await harness.client.post(f"{path}/approve", headers=practice.admin),
        await harness.client.put(path, headers=practice.admin, json={"question": ROS_QUESTION, "codes": ["99309"]}),
        await harness.client.delete(path, headers=practice.admin),
        await harness.client.post(f"{rules_path(project)}/draft", headers=practice.admin, json={"text": "Flag 99310."}),
    ]
    listed = await harness.client.get(rules_path(project), headers=practice.admin)

    assert [answer.status_code for answer in changes] == [409, 409, 409, 409]
    assert [(item["status"], item["params"]["codes"]) for item in listed.json()["rules"]] == [("proposed", ["99310"])]
    assert text_model.calls[1:] == []


async def test_a_voided_note_no_longer_counts_toward_a_rule(harness, icd_catalog, text_model, monkeypatch):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    answers = answering(monkeypatch)
    unsigned_high, signed_high, _ = await _three_notes(harness, practice, icd_catalog, project)
    rule = await _question(harness, practice, project, text_model, ["99310"])
    answers.every[rule] = "flagged"
    await harness.client.post(f"{rules_path(project)}/{rule}/approve", headers=practice.admin)

    voided = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [signed_high], "reason": "Uploaded twice"}
    )
    listed = await harness.client.get(rules_path(project), headers=practice.admin)

    assert voided.status_code == 200, voided.text
    assert listed.json()["rules"][0]["hits"] == 1
    assert await _flagged(harness, practice, project, rule) == [unsigned_high]


async def test_a_note_whose_audit_did_not_check_the_element_is_counted_as_not_checked_and_not_as_clear(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, project, 1, report=UNSIGNED, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, report=PROGRESS, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 3, report=SIGNED, billed=NURSING_99310)
    [rule] = (await drafted(harness, practice, project, text_model, UNSIGNED_HIGH, rules=[UNSIGNED_RULE]))["rules"]

    approved = await harness.client.post(f"{rules_path(project)}/{rule['id']}/approve", headers=practice.admin)

    [view] = approved.json()["rules"]
    assert (view["hits"], view["unchecked"]) == (1, 1)


async def test_a_question_left_unanswered_counts_as_not_checked_and_one_outside_its_codes_counts_as_neither(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    answers = answering(monkeypatch)
    flagged, met, _ = await _three_notes(harness, practice, icd_catalog, project)
    every_visit = await _question(harness, practice, project, text_model, [])
    [office_only] = await rules_beside(every_visit, [("custom", {"question": ROS_QUESTION, "codes": ["99214"]})])
    answers.by_note = {flagged: {every_visit: "flagged", office_only: "flagged"}, met: {every_visit: "met"}}
    await harness.client.post(f"{rules_path(project)}/{every_visit}/approve", headers=practice.admin)

    approved = await harness.client.post(f"{rules_path(project)}/{office_only}/approve", headers=practice.admin)

    assert approved.status_code == 200, approved.text
    views = {view["id"]: view for view in approved.json()["rules"]}

    assert (views[every_visit]["hits"], views[every_visit]["unchecked"]) == (1, 1)
    assert (views[office_only]["hits"], views[office_only]["unchecked"]) == (0, 0)
    assert await _flagged(harness, practice, project, every_visit) == [flagged]


async def test_re_evaluation_reads_the_project_a_page_at_a_time_and_flags_every_note(
    harness, icd_catalog, text_model, monkeypatch
):
    monkeypatch.setattr("app.services.rule_checks.NOTES_PER_PAGE", 2)
    monkeypatch.setattr("app.services.rule_checks.HIT_ROWS_PER_INSERT", 2)
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    answers = answering(monkeypatch)
    notes = [
        await read_audit_note(harness, practice, icd_catalog, project, index, billed=NURSING_99310)
        for index in range(1, 6)
    ]
    rule = await _question(harness, practice, project, text_model, ["99310"])
    answers.every[rule] = "flagged"

    approved = await harness.client.post(f"{rules_path(project)}/{rule}/approve", headers=practice.admin)

    assert approved.status_code == 200, approved.text
    assert approved.json()["rules"][0]["hits"] == 5
    assert max(len(page) for page in answers.asked) == 2
    assert {note for page in answers.asked for note in page} == set(notes)
    async with SessionFactory() as db:
        hits = set((await db.scalars(select(AuditRuleHit.note_id).where(AuditRuleHit.rule_id == rule))).all())
    assert hits == set(notes)
