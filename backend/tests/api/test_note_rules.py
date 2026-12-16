from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Note, new_id
from app.models.quality import AuditRuleHit
from tests.api.audit_helpers import file_for, project_id, read_audit_note, upload_into
from tests.api.review_helpers import note_detail
from tests.api.rule_helpers import (
    EXAM_QUESTION,
    ROS_QUESTION,
    SYSTEM_WISE,
    answering,
    asked,
    drafted,
    rules_beside,
    rules_path,
)
from tests.builders import practice_with_provider, reviewed_note

NURSING_99310 = "99310, I10"
THIN_QUESTION = "Does the physical exam cover fewer than four body systems?"
BLANKET = "ROS negative except as noted in HPI"


def quoting(monkeypatch, quotes: dict[str, dict[str, str | None]]) -> None:
    async def quotes_for_note(db, note_id: str) -> dict[str, str | None]:
        return quotes.get(note_id, {})

    monkeypatch.setattr("app.services.note_rules.quotes_for_note", quotes_for_note)


async def _project_with_rules(harness, practice, icd_catalog, text_model) -> tuple[str, list[str], dict[str, str]]:
    project = await project_id(harness, practice)
    notes = [
        await read_audit_note(harness, practice, icd_catalog, project, index, billed=NURSING_99310) for index in (1, 2)
    ]
    found = await drafted(
        harness,
        practice,
        project,
        text_model,
        SYSTEM_WISE,
        rules=[asked(ROS_QUESTION, SYSTEM_WISE), asked(EXAM_QUESTION, SYSTEM_WISE)],
    )
    ids = {rule["params"]["question"]: rule["id"] for rule in found["rules"]}
    [thin] = await rules_beside(ids[ROS_QUESTION], [("custom", {"question": THIN_QUESTION, "codes": ["99214"]})])
    return project, notes, {"ros": ids[ROS_QUESTION], "exam": ids[EXAM_QUESTION], "thin": thin}


async def _approve(harness, practice, project: str, rules: list[str]) -> None:
    for rule in rules:
        approved = await harness.client.post(f"{rules_path(project)}/{rule}/approve", headers=practice.admin)
        assert approved.status_code == 200, approved.text


def _statuses(detail: dict) -> dict[str, tuple[str, str | None]]:
    return {item["id"]: (item["status"], item["quote"]) for item in detail["rules"]}


async def test_a_note_lists_each_approved_rule_with_its_answer_its_quote_and_whether_it_applies(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    answers = answering(monkeypatch)
    project, (answered, unanswered), rules = await _project_with_rules(harness, practice, icd_catalog, text_model)
    answers.by_note = {answered: {rules["ros"]: "flagged", rules["exam"]: "met", rules["thin"]: "flagged"}}
    quoting(monkeypatch, {answered: {rules["ros"]: BLANKET, rules["exam"]: None}})
    await _approve(harness, practice, project, [rules["ros"], rules["exam"], rules["thin"]])

    first = await note_detail(harness, practice, answered)
    second = await note_detail(harness, practice, unanswered)

    assert _statuses(first) == {
        rules["ros"]: ("flagged", BLANKET),
        rules["exam"]: ("met", None),
        rules["thin"]: ("not_applicable", None),
    }
    assert _statuses(second) == {
        rules["ros"]: ("not_checked", None),
        rules["exam"]: ("not_checked", None),
        rules["thin"]: ("not_applicable", None),
    }
    ros = next(item for item in first["rules"] if item["id"] == rules["ros"])
    assert (ros["kind"], ros["params"]["question"], ros["params"]["codes"], ros["source"]) == (
        "custom",
        ROS_QUESTION,
        [],
        SYSTEM_WISE,
    )


async def test_a_note_shows_no_rules_until_one_is_approved_and_leaves_proposed_rules_out(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    answers = answering(monkeypatch)
    project, (answered, _), rules = await _project_with_rules(harness, practice, icd_catalog, text_model)
    answers.by_note = {answered: {rules["ros"]: "flagged", rules["exam"]: "flagged"}}
    quoting(monkeypatch, {})

    before = await note_detail(harness, practice, answered)
    await _approve(harness, practice, project, [rules["exam"]])
    after = await note_detail(harness, practice, answered)

    assert before["rules"] == []
    assert _statuses(after) == {rules["exam"]: ("flagged", None)}


async def test_a_note_not_yet_read_shows_every_rule_as_not_checked_even_with_an_old_hit(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    answers = answering(monkeypatch)
    project, _, rules = await _project_with_rules(harness, practice, icd_catalog, text_model)
    quoting(monkeypatch, {})
    uploaded = await upload_into(harness, practice, project, {file_for(3, NURSING_99310): NURSING_99310})
    assert uploaded.status_code == 200, uploaded.text
    async with SessionFactory() as db:
        unread = await db.scalar(select(Note.id).where(Note.project_id == project, Note.current_analysis_id.is_(None)))
    answers.every = {rules["ros"]: "met", rules["exam"]: "met"}
    await _approve(harness, practice, project, [rules["ros"], rules["exam"]])
    async with SessionFactory() as db:
        db.add(
            AuditRuleHit(id=new_id(), practice_id=practice.id, project_id=project, rule_id=rules["ros"], note_id=unread)
        )
        await db.commit()

    detail = await note_detail(harness, practice, unread)

    assert _statuses(detail) == {rules["ros"]: ("not_checked", None), rules["exam"]: ("not_checked", None)}


async def test_a_note_outside_any_project_has_no_rules(harness, icd_catalog):
    practice, note = await reviewed_note(harness, icd_catalog)

    assert (await note_detail(harness, practice, note))["rules"] == []
