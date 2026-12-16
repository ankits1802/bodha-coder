from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
PINNED = re.compile(r"[\w.-]+/[\w.-]+(/[\w.-]+)*@[0-9a-f]{40}")


def _workflows() -> dict[str, dict]:
    return {path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(WORKFLOWS.glob("*.yml"))}


def _steps() -> Iterator[tuple[str, dict]]:
    for name, workflow in _workflows().items():
        for job_name, job in workflow["jobs"].items():
            for step in job.get("steps", []):
                yield f"{name} {job_name}", step


def _action(uses: str) -> str:
    return "/".join(uses.split("@")[0].split("/")[:2])


def test_the_workflows_are_found() -> None:
    assert sorted(_workflows()) == ["canary.yml", "ci.yml", "codeql.yml", "deploy.yml"]


def test_every_action_runs_at_a_full_commit_rather_than_a_movable_tag() -> None:
    used = [(where, step["uses"]) for where, step in _steps() if "uses" in step]

    assert used
    assert [f"{where}: {uses}" for where, uses in used if not PINNED.fullmatch(uses)] == []


def test_each_action_runs_at_the_same_commit_in_every_job() -> None:
    commits: dict[str, set[str]] = {}
    for _, step in _steps():
        if "uses" in step:
            commits.setdefault(_action(step["uses"]), set()).add(step["uses"].split("@")[1])

    assert {action: found for action, found in commits.items() if len(found) > 1} == {}
    assert sorted(commits) == [
        "actions/checkout",
        "actions/setup-node",
        "actions/setup-python",
        "actions/upload-artifact",
        "aws-actions/amazon-ecr-login",
        "aws-actions/configure-aws-credentials",
        "docker/build-push-action",
        "docker/setup-buildx-action",
        "github/codeql-action",
        "opentofu/setup-opentofu",
    ]
