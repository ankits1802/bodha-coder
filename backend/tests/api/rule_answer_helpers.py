from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

from sqlalchemy import select

from app.ai.audit import AuditChecklistOutput, RuleCheck
from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.core.model_prices import ModelPrice, PriceBook
from app.models.quality import AuditRuleHit
from app.models.rule_answers import AuditRuleAnswer, AuditRuleCheck
from app.services.analysis import AnalysisDeps
from tests.api.audit_helpers import file_for, upload_into
from tests.api.quality_helpers import read_as
from tests.api.rule_helpers import asked, drafted, rules_path
from tests.builders import BILLED, Harness, Practice, analysis_deps, marisol_report, patient_named, read_next_note
from tests.fakes import FakeModelClient, ScriptedReviewer

ROS_QUESTION = "Is the review of systems just one line?"
EXAM_QUESTION = "Is the physical exam missing or not documented system by system?"
HELD_QUOTE = "Hypertension above goal, add amlodipine."
FAKE_MODEL = "fake-gemini"
CHECK_MICROUSD = 200_000


def fake_prices() -> PriceBook:
    return PriceBook({FAKE_MODEL: ModelPrice(input=Decimal("1000"), output=Decimal("2000"))})


def checking_deps(harness: Harness, icd_catalog, *answers: str | Exception) -> AnalysisDeps:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(answered()), prices=fake_prices())
    return replace(deps, client=FakeModelClient(list(answers)))


def answered(*checks: RuleCheck) -> ReviewReport:
    audit = AuditChecklistOutput(
        requiredElements=[],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[],
        overallComplianceScore=90,
        auditSummary="Checked.",
        ruleChecks=list(checks),
    )
    return marisol_report().model_copy(update={"audit": audit})


def check_reply(*answers: tuple[str, str, str]) -> str:
    return json.dumps(
        {"ruleChecks": [{"ruleId": rule, "answer": answer, "quote": quote} for rule, answer, quote in answers]}
    )


async def question_rule(
    harness: Harness, practice: Practice, project: str, model: FakeModelClient, question: str, *, approve: bool = True
) -> str:
    [rule] = (await drafted(harness, practice, project, model, question, rules=[asked(question, question)]))["rules"]
    if approve:
        approved = await harness.client.post(f"{rules_path(project)}/{rule['id']}/approve", headers=practice.admin)
        assert approved.status_code == 200, approved.text
    return rule["id"]


async def read_into(
    harness: Harness, practice: Practice, icd_catalog, project: str, index: int, *, report: ReviewReport
) -> tuple[str, ScriptedReviewer]:
    name = file_for(index)
    uploaded = await upload_into(harness, practice, project, {name: BILLED})
    assert uploaded.status_code == 200, uploaded.text
    reviewer = await read_next_note(harness, icd_catalog, read_as(report, patient_named(index)))
    listing = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    return next(item["id"] for item in listing.json()["items"] if item["file_name"] == name), reviewer


async def stored_answers(note_id: str) -> list[tuple[str, str, str | None, bool, bool]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(AuditRuleAnswer).where(AuditRuleAnswer.note_id == note_id))
        return sorted(
            (row.rule_id, row.result, row.quote, row.analysis_id is not None, row.check_id is not None)
            for row in rows.all()
        )


async def hit_pairs(project: str) -> set[tuple[str, str]]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(AuditRuleHit.rule_id, AuditRuleHit.note_id).where(AuditRuleHit.project_id == project)
        )
        return set(rows.tuples().all())


async def project_checks(project: str) -> list[AuditRuleCheck]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(AuditRuleCheck).where(AuditRuleCheck.project_id == project).order_by(AuditRuleCheck.note_id)
        )
        return list(rows.all())
