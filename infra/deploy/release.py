from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

READ_ONLY_FIELDS = frozenset(
    {
        "compatibilities",
        "deleteRequestedAt",
        "deregisteredAt",
        "registeredAt",
        "registeredBy",
        "requiresAttributes",
        "revision",
        "status",
        "taskDefinitionArn",
    }
)
VERSION_NAME = "APP_VERSION"
ACTIONS_APP = "github-actions"
JOB_LINE = re.compile(r"  ([A-Za-z0-9_-]+):\s*")
PASSED = ("completed", "success")
RELEASE_EVENT, RELEASE_BRANCH = "push", "main"


class ReleaseError(Exception):
    pass


def read_json(path: str) -> object:
    return json.loads(Path(path).read_bytes())


def registration(described: dict, container: str, image: str, version: str) -> dict:
    live = described.get("taskDefinition", described)
    containers = live["containerDefinitions"]
    if container not in [item.get("name") for item in containers]:
        raise ReleaseError(f"{live.get('family')} has no container named {container}")
    body = {key: value for key, value in live.items() if key not in READ_ONLY_FIELDS}
    body["containerDefinitions"] = [
        released(item, image, version) if item.get("name") == container else item for item in containers
    ]
    return body


def released(definition: dict, image: str, version: str) -> dict:
    environment = [item for item in definition.get("environment", []) if item.get("name") != VERSION_NAME]
    return {**definition, "image": image, "environment": [*environment, {"name": VERSION_NAME, "value": version}]}


def workflow_jobs(text: str) -> list[str]:
    jobs: list[str] = []
    inside = False
    for line in text.splitlines():
        if line[:1].strip():
            inside = line.rstrip() == "jobs:"
        elif inside and (job := JOB_LINE.fullmatch(line)):
            jobs.append(job.group(1))
    if not jobs:
        raise ReleaseError("The CI workflow names no jobs")
    return jobs


def listed(pages: object, key: str) -> list[dict]:
    return [item for page in (pages if isinstance(pages, list) else [pages]) for item in page.get(key, [])]


def main_suites(pages: object, commit: str) -> set[int]:
    wanted = (commit, RELEASE_EVENT, RELEASE_BRANCH)
    return {
        run["check_suite_id"]
        for run in listed(pages, "workflow_runs")
        if (run.get("head_sha"), run.get("event"), run.get("head_branch")) == wanted
    }


def commit_runs(pages: object, commit: str, suites: set[int]) -> list[dict]:
    return [
        run
        for run in listed(pages, "check_runs")
        if run.get("head_sha") == commit
        and (run.get("app") or {}).get("slug") == ACTIONS_APP
        and (run.get("check_suite") or {}).get("id") in suites
    ]


def ci_problems(runs: list[dict], jobs: list[str]) -> list[str]:
    latest = {run["name"]: run for run in sorted(runs, key=lambda run: run["id"])}
    problems = []
    for job in jobs:
        run = latest.get(job)
        if run is None:
            problems.append(f"{job}: no run")
        elif (run.get("status"), run.get("conclusion")) != PASSED:
            problems.append(f"{job}: {run.get('conclusion') or run.get('status')}")
    return problems


def failure_text(described: dict) -> str:
    parts = [
        " ".join(str(failure[key]) for key in ("arn", "reason", "detail") if failure.get(key))
        for failure in described.get("failures") or []
    ]
    return "; ".join(parts) or "no failure given"


def migration_state(described: dict) -> tuple[str, str]:
    tasks = described.get("tasks") or []
    if len(tasks) != 1:
        raise ReleaseError(f"ECS gave {len(tasks)} migrate tasks instead of one ({failure_text(described)})")
    task = tasks[0]
    if task.get("lastStatus") != "STOPPED":
        return "running", task["taskArn"]
    codes = [container.get("exitCode") for container in task.get("containers", [])]
    if codes and all(code == 0 for code in codes):
        return "succeeded", task["taskArn"]
    raise ReleaseError(f"The migrate task {task['taskArn']} stopped {stop_text(task)}")


def stop_text(task: dict) -> str:
    containers = task.get("containers", [])
    codes = [str(item["exitCode"]) for item in containers if item.get("exitCode") is not None]
    reasons = [task.get("stopCode"), task.get("stoppedReason"), *(item.get("reason") for item in containers)]
    exited = f"with exit code {', '.join(codes)}" if codes else "without an exit code"
    return f"{exited}: {'; '.join(reason for reason in reasons if reason) or 'no reason given'}"


def short(arn: str | None) -> str:
    return (arn or "no revision").rsplit("/", 1)[-1]


def service_state(service: dict, revision: str) -> tuple[str, str]:
    deployments = service.get("deployments") or []
    primary = next((item for item in deployments if item.get("status") == "PRIMARY"), {})
    if service.get("status") != "ACTIVE":
        return "failed", f"is {service.get('status')}"
    if primary.get("taskDefinition") != revision:
        return "failed", f"runs {short(primary.get('taskDefinition'))}, not {short(revision)}"
    rollout = primary.get("rolloutState")
    if rollout == "FAILED":
        return "failed", f"could not start {short(revision)}: {primary.get('rolloutStateReason')}"
    counts = f"{primary.get('runningCount')} of {primary.get('desiredCount')} tasks, rollout {rollout}"
    settled = len(deployments) == 1 and primary.get("runningCount") == primary.get("desiredCount")
    if settled and (rollout == "COMPLETED" or primary.get("desiredCount") == 0):
        return "done", f"runs {short(revision)}, {counts}"
    return "waiting", f"is starting {short(revision)}, {counts}"


def rollout_states(described: dict, expected: dict[str, str]) -> dict[str, tuple[str, str]]:
    services = {service["serviceName"]: service for service in described.get("services") or []}
    wanted = expected or {name: service["taskDefinition"] for name, service in services.items()}
    missing = sorted(set(wanted) - set(services))
    if missing:
        raise ReleaseError(f"ECS did not describe {', '.join(missing)} ({failure_text(described)})")
    return {name: service_state(services[name], revision) for name, revision in wanted.items()}


def rollout_verdict(states: dict[str, tuple[str, str]]) -> str:
    kinds = {kind for kind, _ in states.values()}
    if "failed" in kinds:
        return "failed"
    return "done" if kinds == {"done"} else "waiting"


def expected_revisions(pairs: list[str]) -> dict[str, str]:
    malformed = [pair for pair in pairs if "=" not in pair]
    if malformed:
        raise ReleaseError(f"--expected takes service=revision, not {', '.join(malformed)}")
    return dict(pair.split("=", 1) for pair in pairs)


def print_ci_gate(args: argparse.Namespace) -> str:
    jobs = workflow_jobs(Path(args.workflow).read_text(encoding="utf-8"))
    suites = main_suites(read_json(args.workflow_runs), args.commit)
    problems = ci_problems(commit_runs(read_json(args.check_runs), args.commit, suites), jobs)
    if problems:
        raise ReleaseError(f"CI has not passed on {args.commit} in {args.repository}: {'; '.join(problems)}")
    return f"CI passed on {args.commit} in {args.repository}: {', '.join(jobs)}\n"


def print_registration(args: argparse.Namespace) -> str:
    body = registration(read_json(args.described), args.container, args.image, args.app_version)
    return json.dumps(body, indent=2) + "\n"


def print_migration(args: argparse.Namespace) -> str:
    state, task = migration_state(read_json(args.described))
    return f"{state} {task}\n"


def print_rollout(args: argparse.Namespace) -> str:
    states = rollout_states(read_json(args.described), expected_revisions(args.expected or []))
    lines = [f"{name} {kind}: {detail}" for name, (kind, detail) in states.items()]
    return "\n".join([rollout_verdict(states), *lines]) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="release.py")
    commands = parser.add_subparsers(required=True)
    gate = commands.add_parser("ci-gate")
    gate.add_argument("--repository", required=True)
    gate.add_argument("--commit", required=True)
    gate.add_argument("--workflow", required=True)
    gate.add_argument("workflow_runs")
    gate.add_argument("check_runs")
    gate.set_defaults(run=print_ci_gate)
    body = commands.add_parser("task-definition")
    body.add_argument("--container", required=True)
    body.add_argument("--image", required=True)
    body.add_argument("--app-version", required=True)
    body.add_argument("described")
    body.set_defaults(run=print_registration)
    migration = commands.add_parser("migration")
    migration.add_argument("described")
    migration.set_defaults(run=print_migration)
    rollout = commands.add_parser("rollout")
    rollout.add_argument("--expected", action="append")
    rollout.add_argument("described")
    rollout.set_defaults(run=print_rollout)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        sys.stdout.write(args.run(args))
    except ReleaseError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
