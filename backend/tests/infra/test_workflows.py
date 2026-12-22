from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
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


def test_the_images_and_the_tools_that_build_them_are_named_by_digest() -> None:
    bases = [
        line.split()[1]
        for name in ("backend", "frontend")
        for line in (ROOT / name / "Dockerfile").read_text(encoding="utf-8").splitlines()
        if line.startswith("FROM ")
    ]
    builder = next(step for step in _deploy()["steps"] if _action(step.get("uses", "")) == "docker/setup-buildx-action")

    assert len(bases) == 5
    assert [image for image in [*bases, builder["with"]["driver-opts"]] if not DIGEST.search(image)] == []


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


def _deploy() -> dict:
    return _workflows()["deploy.yml"]["jobs"]["deploy"]


def _script_minutes(name: str) -> int:
    script = (ROOT / "infra" / "deploy" / "release.sh").read_text(encoding="utf-8")
    return int(re.search(rf"^{name}=(\d+)$", script, re.MULTILINE).group(1))


def test_the_release_runs_on_credentials_taken_just_before_it() -> None:
    steps = _deploy()["steps"]
    taken = steps[[step.get("run") for step in steps].index("bash infra/deploy/release.sh release") - 1]

    assert _action(taken["uses"]) == "aws-actions/configure-aws-credentials"
    assert taken["with"] == {
        "role-to-assume": "${{ vars.AWS_DEPLOY_ROLE_ARN }}",
        "aws-region": "${{ vars.AWS_REGION }}",
        "unset-current-credentials": True,
    }


def test_the_release_waits_end_inside_one_role_session_and_the_job_time_limit() -> None:
    role = (ROOT / "infra" / "tofu" / "modules" / "deploy" / "main.tf").read_text(encoding="utf-8")
    session_minutes = int(re.search(r"max_session_duration\s*=\s*(\d+)", role).group(1)) // 60
    waits = _script_minutes("MIGRATION_MINUTES") + _script_minutes("ROLLOUT_MINUTES")

    assert waits + 10 <= session_minutes
    assert waits + 30 <= _deploy()["timeout-minutes"]


def test_the_release_decides_from_what_ecs_reports_rather_than_from_a_waiter() -> None:
    assert "aws ecs wait" not in (ROOT / "infra" / "deploy" / "release.sh").read_text(encoding="utf-8")


def test_the_deploy_requires_ci_to_have_passed_before_it_takes_any_credentials() -> None:
    steps = _deploy()["steps"]
    gate = [step.get("run") for step in steps].index("bash infra/deploy/release.sh gate")
    actions = [_action(step.get("uses", "")) for step in steps]

    assert gate < actions.index("aws-actions/configure-aws-credentials")
    assert steps[gate]["env"] == {"GH_TOKEN": "${{ github.token }}", "CI_REPOSITORY": "ankits1802/bodha-coder"}


def test_the_gate_reads_the_repository_where_ci_runs() -> None:
    conditions = {job["if"] for job in _workflows()["ci.yml"]["jobs"].values()}

    assert conditions == {"github.repository == 'ankits1802/bodha-coder'"}


def test_jobs_in_the_production_environment_run_only_from_main() -> None:
    production = [(where, job) for where, job in _jobs() if job.get("environment") == "production"]

    assert [where for where, _ in production] == ["canary.yml canary", "deploy.yml deploy"]
    assert [where for where, job in production if "github.ref == 'refs/heads/main'" not in job["if"]] == []
