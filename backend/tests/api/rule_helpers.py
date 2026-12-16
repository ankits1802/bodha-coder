from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.ai.audit import AuditChecklistOutput, RequiredElement
from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.models import new_id
from app.models.quality import AuditProjectRule
from tests.builders import Harness, Practice, marisol_report
from tests.fakes import FakeModelClient

ROS_QUESTION = "Is the review of systems missing or not documented system by system?"
EXAM_QUESTION = "Is the physical exam missing or not documented system by system?"
SYSTEM_WISE = "Look for system wise ROS and physical exam"
PRACTICE_RULES = "/api/practice/rules"


def rules_path(project: str) -> str:
    return f"/api/audits/{project}/rules"


def drafted_rule(kind: str, source: str, **settings: Any) -> dict[str, Any]:
    empty = {"question": None, "codes": [], "element": None}
    return {"kind": kind, "source": source, **empty, **settings}


def asked(question: str, source: str, codes: Sequence[str] = ()) -> dict[str, Any]:
    return drafted_rule("custom", source, question=question, codes=list(codes))


async def drafted(
    harness: Harness,
    practice: Practice,
    project: str,
    model: FakeModelClient,
    text: str,
    *,
    rules: list[dict[str, Any]],
    unmapped: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    model.answers.append(json.dumps({"rules": rules, "unmapped": unmapped or []}))
    answer = await harness.client.post(f"{rules_path(project)}/draft", headers=practice.admin, json={"text": text})
    assert answer.status_code == 200, answer.text
    return answer.json()


@dataclass
class Answers:
    every: dict[str, str] = field(default_factory=dict)
    by_note: dict[str, dict[str, str]] = field(default_factory=dict)
    asked: list[list[str]] = field(default_factory=list)

    async def answers_for_notes(self, db, project_id: str, note_ids: Sequence[str]) -> dict[str, dict[str, str]]:
        self.asked.append(list(note_ids))
        return {note_id: {**self.every, **self.by_note.get(note_id, {})} for note_id in note_ids}


def answering(monkeypatch) -> Answers:
    answers = Answers()
    monkeypatch.setattr("app.services.rule_checks.answers_for_notes", answers.answers_for_notes)
    return answers


async def rules_beside(beside: str, rows: Sequence[tuple[str, dict[str, Any]]]) -> list[str]:
    async with SessionFactory() as db:
        model = await db.get_one(AuditProjectRule, beside)
        made = [
            AuditProjectRule(
                id=new_id(),
                practice_id=model.practice_id,
                project_id=model.project_id,
                draft_id=model.draft_id,
                kind=kind,
                params=params,
                source=model.source,
                status=model.status,
                created_by=model.created_by,
            )
            for kind, params in rows
        ]
        db.add_all(made)
        await db.commit()
        return [rule.id for rule in made]


async def practice_drafted(
    harness: Harness,
    practice: Practice,
    model: FakeModelClient,
    text: str,
    *,
    rules: list[dict[str, Any]],
    unmapped: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    model.answers.append(json.dumps({"rules": rules, "unmapped": unmapped or []}))
    answer = await harness.client.post(f"{PRACTICE_RULES}/draft", headers=practice.admin, json={"text": text})
    assert answer.status_code == 200, answer.text
    return answer.json()


def audited(*elements: tuple[str, bool]) -> ReviewReport:
    audit = AuditChecklistOutput(
        requiredElements=[RequiredElement(element=name, present=present) for name, present in elements],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[],
        overallComplianceScore=90,
        auditSummary="Checked.",
    )
    return marisol_report().model_copy(update={"audit": audit})


def by_kind(rules: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {rule["kind"]: rule for rule in rules}
