from __future__ import annotations

import json
from typing import Any

from app.ai.audit import AuditChecklistOutput, RequiredElement
from app.ai.contracts import ReviewReport
from tests.builders import Harness, Practice, marisol_report
from tests.fakes import FakeModelClient

PRACTICE_RULES = "/api/practice/rules"


def rules_path(project: str) -> str:
    return f"/api/audits/{project}/rules"


def drafted_rule(part: int, kind: str, **settings: Any) -> dict[str, Any]:
    empty = {"count": None, "systems": [], "codes": [], "element": None, "combines": []}
    return {"part": part, "kind": kind, **empty, **settings}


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


async def practice_drafted(
    harness: Harness, practice: Practice, model: FakeModelClient, text: str, *, rules: list[dict[str, Any]]
) -> dict[str, Any]:
    model.answers.append(json.dumps({"rules": rules, "unmapped": []}))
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
