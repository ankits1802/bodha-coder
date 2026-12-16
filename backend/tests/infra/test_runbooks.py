from __future__ import annotations

import re

from tests.infra.tofu import ROOT, TOFU

RUNBOOKS = (ROOT / "docs" / "DEPLOY.md", ROOT / "docs" / "OPERATIONS.md", TOFU / "README.md")


def test_no_runbook_points_a_service_at_the_newest_tofu_revision() -> None:
    for path in RUNBOOKS:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"update-service[^`]*--task-definition", text), path.name


def test_tofu_task_definition_changes_roll_out_by_running_the_deploy_again() -> None:
    readme = (TOFU / "README.md").read_text(encoding="utf-8")
    rollout = readme[readme.index("## Rolling out a change") : readme.index("## First run")]

    assert "re-run it for the current SHA" in rollout
    assert "use it\nonly when a secret's value changed under the same ARN" in rollout
    for path in RUNBOOKS:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"(?i)\b(?:release \(or force|force a new\s+deployment\.)", text), path.name
