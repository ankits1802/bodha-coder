from __future__ import annotations

import json

import pytest
import yaml

from tests.infra.deploy_release import FIXTURES, ROOT, fixture, release

CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
CI_JOBS = ["hygiene", "backend", "frontend", "e2e", "load", "images", "infra"]
COMMIT = "7a1d3c5e9b2f4a6c8e0d1b3f5a7c9e1d3b5f7a9c"
REPOSITORY = "example/bodha-coder"
ACTIONS = {"id": 15368, "slug": "github-actions", "name": "GitHub Actions"}


MAIN_SUITE, PULL_REQUEST_SUITE = 52000000001, 52000000004


def _runs() -> list[dict]:
    return release.commit_runs(fixture("check_runs.json"), COMMIT, {MAIN_SUITE})


def _later(job: str, status: str, conclusion: str | None, app: dict = ACTIONS) -> dict:
    return {
        "id": 62000000001,
        "name": job,
        "head_sha": COMMIT,
        "status": status,
        "conclusion": conclusion,
        "check_suite": {"id": MAIN_SUITE},
        "app": app,
    }


def _gate(tmp_path, pages: object) -> int:
    saved = tmp_path / "check_runs.json"
    saved.write_text(json.dumps(pages), encoding="utf-8")
    runs = str(FIXTURES / "workflow_runs.json")
    named = ["--repository", REPOSITORY, "--commit", COMMIT, "--workflow", str(CI_WORKFLOW)]
    return release.main(["ci-gate", *named, runs, str(saved)])


def test_the_gate_requires_every_job_of_the_ci_workflow() -> None:
    text = CI_WORKFLOW.read_text(encoding="utf-8")

    assert release.workflow_jobs(text) == CI_JOBS
    assert release.workflow_jobs(text) == list(yaml.safe_load(text)["jobs"])


def test_every_ci_job_reports_its_check_run_under_its_own_id() -> None:
    jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]

    assert [name for name, job in jobs.items() if "name" in job or "strategy" in job] == []


def test_a_commit_whose_ci_jobs_all_succeeded_passes_after_a_rerun_of_a_failed_job() -> None:
    assert release.ci_problems(_runs(), CI_JOBS) == []


@pytest.mark.parametrize(
    ("status", "conclusion", "shown"),
    [
        ("completed", "failure", "failure"),
        ("completed", "cancelled", "cancelled"),
        ("completed", "skipped", "skipped"),
        ("completed", "timed_out", "timed_out"),
        ("completed", "neutral", "neutral"),
        ("completed", "action_required", "action_required"),
        ("completed", "stale", "stale"),
        ("in_progress", None, "in_progress"),
        ("queued", None, "queued"),
        ("waiting", None, "waiting"),
        ("pending", None, "pending"),
    ],
)
def test_a_latest_run_that_did_not_succeed_stops_the_release(status: str, conclusion: str | None, shown: str) -> None:
    runs = [*_runs(), _later("load", status, conclusion)]

    assert release.ci_problems(runs, CI_JOBS) == [f"load: {shown}"]


def test_a_failure_after_a_success_stops_the_release() -> None:
    assert release.ci_problems([*_runs(), _later("backend", "completed", "failure")], CI_JOBS) == ["backend: failure"]


def test_a_job_without_a_run_stops_the_release() -> None:
    runs = [run for run in _runs() if run["name"] != "load"]

    assert release.ci_problems(runs, CI_JOBS) == ["load: no run"]


def test_runs_for_another_commit_do_not_count() -> None:
    runs = release.commit_runs(fixture("check_runs.json"), "0" * 40, {MAIN_SUITE})

    assert release.ci_problems(runs, CI_JOBS) == [f"{job}: no run" for job in CI_JOBS]


def test_only_runs_by_github_actions_count() -> None:
    page = fixture("check_runs.json")[0]
    page["check_runs"] = [run for run in page["check_runs"] if run["name"] != "load"]
    page["check_runs"].append(_later("load", "completed", "success", {"id": 8329, "slug": "vercel", "name": "Vercel"}))

    assert {run["app"]["slug"] for run in _runs()} == {"github-actions"}
    assert release.ci_problems(release.commit_runs(page, COMMIT, {MAIN_SUITE}), CI_JOBS) == ["load: no run"]


def test_only_the_ci_run_of_the_push_to_main_counts() -> None:
    assert release.main_suites(fixture("workflow_runs.json"), COMMIT) == {MAIN_SUITE}
    assert release.main_suites(fixture("workflow_runs.json"), "0" * 40) == set()


def test_a_pull_request_that_passed_does_not_stand_in_for_a_push_that_failed(tmp_path, capsys) -> None:
    pages = fixture("check_runs.json")
    passed = {**_later("e2e", "completed", "success"), "id": 62000000002, "check_suite": {"id": PULL_REQUEST_SUITE}}
    pages.append({"total_count": 2, "check_runs": [_later("e2e", "completed", "failure"), passed]})

    assert _gate(tmp_path, pages) == 1
    assert "e2e: failure" in capsys.readouterr().err


def test_one_page_and_the_list_of_pages_read_the_same() -> None:
    assert release.commit_runs(fixture("check_runs.json")[0], COMMIT, {MAIN_SUITE}) == _runs()


def test_a_workflow_without_jobs_is_refused() -> None:
    with pytest.raises(release.ReleaseError, match="^The CI workflow names no jobs$"):
        release.workflow_jobs("name: CI\non:\n  push:\n    branches: [main]\n")


def test_the_command_says_which_jobs_passed(tmp_path, capsys) -> None:
    assert _gate(tmp_path, fixture("check_runs.json")) == 0

    assert capsys.readouterr().out == (
        f"CI passed on {COMMIT} in {REPOSITORY}: hygiene, backend, frontend, e2e, load, images, infra\n"
    )


def test_the_command_fails_naming_every_job_that_did_not_pass(tmp_path, capsys) -> None:
    pages = fixture("check_runs.json")
    pages[0]["check_runs"] = [run for run in pages[0]["check_runs"] if run["name"] != "load"]
    pages.append({"total_count": 1, "check_runs": [_later("images", "completed", "failure")]})

    assert _gate(tmp_path, pages) == 1

    assert capsys.readouterr().err == (
        f"CI has not passed on {COMMIT} in {REPOSITORY}: load: no run; images: failure\n"
    )
