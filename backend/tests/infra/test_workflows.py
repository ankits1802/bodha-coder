from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
PINNED = re.compile(r"[\w.-]+/[\w.-]+(/[\w.-]+)*@[0-9a-f]{40}")


def _workflows() -> dict[str, dict]:
    return {path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(WORKFLOWS.glob("*.yml"))}


def _jobs() -> Iterator[tuple[str, dict]]:
    for name, workflow in _workflows().items():
        for job_name, job in workflow["jobs"].items():
            yield f"{name} {job_name}", job


def _steps() -> Iterator[tuple[str, dict]]:
    for where, job in _jobs():
        for step in job.get("steps", []):
            yield where, step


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


def test_every_workflow_sets_what_its_token_may_do() -> None:
    assert [name for name, workflow in _workflows().items() if "permissions" not in workflow] == []
    assert _workflows()["ci.yml"]["permissions"] == {"contents": "read"}


def test_no_checkout_leaves_the_token_in_the_workspace() -> None:
    checkouts = [(where, step) for where, step in _steps() if _action(step.get("uses", "")) == "actions/checkout"]

    assert checkouts
    assert [where for where, step in checkouts if step.get("with", {}).get("persist-credentials") is not False] == []


def test_every_job_has_a_time_limit() -> None:
    assert [where for where, job in _jobs() if "timeout-minutes" not in job] == []


def test_a_push_to_main_never_cancels_the_ci_run_of_an_earlier_commit() -> None:
    assert _workflows()["ci.yml"]["concurrency"] == {
        "group": "ci-${{ github.event_name == 'pull_request' && github.ref || github.sha }}",
        "cancel-in-progress": True,
    }
