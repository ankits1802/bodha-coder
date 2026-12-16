from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

from httpx import Response
from sqlalchemy import func, select

from app.ai.audit import AuditChecklistOutput, RuleCheck
from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.core.model_prices import ModelPrice, PriceBook
from app.models import CodeSet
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
    harness: Harness,
    practice: Practice,
    project: str,
    model: FakeModelClient,
    question: str,
    *,
    approve: bool = True,
    codes: Sequence[str] = (),
) -> str:
    rules = [asked(question, question, codes)]
    [rule] = (await drafted(harness, practice, project, model, question, rules=rules))["rules"]
    if approve:
        approved = await harness.client.post(f"{rules_path(project)}/{rule['id']}/approve", headers=practice.admin)
        assert approved.status_code == 200, approved.text
    return rule["id"]


async def read_into(
    harness: Harness,
    practice: Practice,
    icd_catalog,
    project: str,
    index: int,
    *,
    report: ReviewReport,
    billed: str = BILLED,
) -> tuple[str, ScriptedReviewer]:
    name = file_for(index, billed)
    uploaded = await upload_into(harness, practice, project, {name: billed})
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


def checks_path(project: str) -> str:
    return f"/api/audits/{project}/rules/checks"


async def estimate_checks(harness: Harness, practice: Practice, project: str) -> dict[str, Any]:
    estimate = await harness.client.post(f"{checks_path(project)}/estimate", headers=practice.admin)
    assert estimate.status_code == 200, estimate.text
    return estimate.json()


async def start_checks_as_shown(harness: Harness, practice: Practice, project: str) -> Response:
    shown = await estimate_checks(harness, practice, project)
    return await harness.client.post(checks_path(project), headers=practice.admin, json=shown)


async def bill_again(note_id: str, code: str) -> None:
    async with SessionFactory() as db:
        latest = await db.scalar(
            select(func.max(CodeSet.revision)).where(CodeSet.note_id == note_id, CodeSet.kind == "billed")
        )
        billed = [{"code": code, "type": "CPT", "modifiers": [], "units": 1}]
        db.add(CodeSet(note_id=note_id, kind="billed", revision=(latest or 0) + 1, codes=billed, reason="edited"))
        await db.commit()


async def project_checks(project: str) -> list[AuditRuleCheck]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(AuditRuleCheck).where(AuditRuleCheck.project_id == project).order_by(AuditRuleCheck.note_id)
        )
        return list(rows.all())
