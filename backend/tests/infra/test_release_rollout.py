from __future__ import annotations

import json

import pytest

from tests.infra.deploy_release import fixture, release

PREFIX = "arn:aws:ecs:us-east-1:123456789012:task-definition/"
EXPECTED = {
    "api": f"{PREFIX}bodha-staging-api:43",
    "worker": f"{PREFIX}bodha-staging-worker:18",
    "reader": f"{PREFIX}bodha-staging-reader:17",
    "web": f"{PREFIX}bodha-staging-web:40",
}
RELEASED = {
    "api": ("done", "runs bodha-staging-api:43, 2 of 2 tasks, rollout COMPLETED"),
    "worker": ("done", "runs bodha-staging-worker:18, 1 of 1 tasks, rollout COMPLETED"),
    "reader": ("done", "runs bodha-staging-reader:17, 0 of 0 tasks, rollout COMPLETED"),
    "web": ("done", "runs bodha-staging-web:40, 1 of 1 tasks, rollout COMPLETED"),
}
ROLLED_BACK = ("failed", "runs bodha-staging-worker:17, not bodha-staging-worker:18")
WEB_SERVICE = "arn:aws:ecs:us-east-1:123456789012:service/bodha-staging/web"


def _deployment(revision: str, *, status: str = "PRIMARY", rollout: str, running: int, desired: int) -> dict:
    return {
        "status": status,
        "taskDefinition": f"{PREFIX}{revision}",
        "desiredCount": desired,
        "runningCount": running,
        "rolloutState": rollout,
        "rolloutStateReason": "ECS deployment circuit breaker: tasks failed to start." if rollout == "FAILED" else "",
    }


def _released_with(name: str, *deployments: dict) -> dict:
    described = fixture("services_released.json")
    next(item for item in described["services"] if item["serviceName"] == name)["deployments"] = list(deployments)
    return described


def _states(described: dict) -> dict[str, tuple[str, str]]:
    return release.rollout_states(described, EXPECTED)


def test_a_release_whose_services_all_run_the_new_revisions_is_done() -> None:
    states = _states(fixture("services_released.json"))

    assert states == RELEASED
    assert release.rollout_verdict(states) == "done"


def test_a_service_the_circuit_breaker_is_rolling_back_fails_the_release() -> None:
    states = _states(fixture("services_worker_rolled_back.json"))

    assert states == {**RELEASED, "worker": ROLLED_BACK}
    assert release.rollout_verdict(states) == "failed"


def test_a_service_rolled_back_to_a_steady_old_revision_fails_the_release() -> None:
    described = _released_with(
        "worker", _deployment("bodha-staging-worker:17", rollout="COMPLETED", running=1, desired=1)
    )

    assert _states(described)["worker"] == ROLLED_BACK


def test_a_new_deployment_marked_failed_fails_the_release_before_the_rollback_starts() -> None:
    described = _released_with("worker", _deployment("bodha-staging-worker:18", rollout="FAILED", running=0, desired=1))

    assert _states(described)["worker"] == (
        "failed",
        "could not start bodha-staging-worker:18: ECS deployment circuit breaker: tasks failed to start.",
    )


def test_a_service_still_replacing_its_tasks_is_waited_for() -> None:
    described = _released_with(
        "api",
        _deployment("bodha-staging-api:43", rollout="IN_PROGRESS", running=1, desired=2),
        _deployment("bodha-staging-api:42", status="ACTIVE", rollout="COMPLETED", running=2, desired=2),
    )

    states = _states(described)

    assert states["api"] == ("waiting", "is starting bodha-staging-api:43, 1 of 2 tasks, rollout IN_PROGRESS")
    assert release.rollout_verdict(states) == "waiting"


def test_a_running_service_is_waited_for_until_ecs_completes_its_rollout() -> None:
    described = _released_with("api", _deployment("bodha-staging-api:43", rollout="IN_PROGRESS", running=2, desired=2))

    assert _states(described)["api"] == (
        "waiting",
        "is starting bodha-staging-api:43, 2 of 2 tasks, rollout IN_PROGRESS",
    )


def test_a_service_at_zero_tasks_is_released_once_the_new_revision_is_its_only_deployment() -> None:
    described = _released_with(
        "reader", _deployment("bodha-staging-reader:17", rollout="IN_PROGRESS", running=0, desired=0)
    )

    assert _states(described)["reader"] == ("done", "runs bodha-staging-reader:17, 0 of 0 tasks, rollout IN_PROGRESS")


def test_a_service_at_zero_tasks_is_waited_for_while_its_old_deployment_is_listed() -> None:
    described = _released_with(
        "reader",
        _deployment("bodha-staging-reader:17", rollout="IN_PROGRESS", running=0, desired=0),
        _deployment("bodha-staging-reader:16", status="ACTIVE", rollout="COMPLETED", running=0, desired=0),
    )

    assert _states(described)["reader"] == (
        "waiting",
        "is starting bodha-staging-reader:17, 0 of 0 tasks, rollout IN_PROGRESS",
    )


def test_a_worker_stopped_for_a_release_that_stops_reading_counts_as_released() -> None:
    described = _released_with(
        "worker", _deployment("bodha-staging-worker:18", rollout="COMPLETED", running=0, desired=0)
    )

    assert _states(described)["worker"] == ("done", "runs bodha-staging-worker:18, 0 of 0 tasks, rollout COMPLETED")


def test_a_service_that_is_not_active_fails_the_release() -> None:
    described = fixture("services_released.json")
    described["services"][3]["status"] = "DRAINING"

    assert _states(described)["web"] == ("failed", "is DRAINING")


def test_a_service_ecs_does_not_describe_stops_the_check() -> None:
    described = fixture("services_released.json")
    described["services"] = described["services"][:3]
    described["failures"] = [{"arn": WEB_SERVICE, "reason": "MISSING"}]

    with pytest.raises(release.ReleaseError) as raised:
        _states(described)

    assert str(raised.value) == f"ECS did not describe web ({WEB_SERVICE} MISSING)"


def test_a_failed_service_decides_the_verdict_while_another_is_still_starting() -> None:
    assert release.rollout_verdict({"api": ("waiting", ""), "worker": ("failed", ""), "web": ("done", "")}) == "failed"


def test_without_expected_revisions_each_service_is_judged_against_its_own() -> None:
    states = release.rollout_states(fixture("services_worker_rolled_back.json"), {})

    assert states == {
        **RELEASED,
        "worker": ("waiting", "is starting bodha-staging-worker:17, 0 of 1 tasks, rollout IN_PROGRESS"),
    }


def test_the_command_prints_the_verdict_then_one_line_per_service(tmp_path, capsys) -> None:
    saved = tmp_path / "services.json"
    saved.write_text(json.dumps(fixture("services_released.json")), encoding="utf-8")

    assert release.main(["rollout", str(saved)]) == 0

    assert capsys.readouterr().out.splitlines() == [
        "done",
        "api done: runs bodha-staging-api:43, 2 of 2 tasks, rollout COMPLETED",
        "worker done: runs bodha-staging-worker:18, 1 of 1 tasks, rollout COMPLETED",
        "reader done: runs bodha-staging-reader:17, 0 of 0 tasks, rollout COMPLETED",
        "web done: runs bodha-staging-web:40, 1 of 1 tasks, rollout COMPLETED",
    ]


def test_the_command_compares_with_the_revisions_it_is_given(tmp_path, capsys) -> None:
    saved = tmp_path / "services.json"
    saved.write_text(json.dumps(fixture("services_worker_rolled_back.json")), encoding="utf-8")
    expected = [argument for name, revision in EXPECTED.items() for argument in ("--expected", f"{name}={revision}")]

    assert release.main(["rollout", *expected, str(saved)]) == 0

    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == "failed"
    assert printed[2] == "worker failed: runs bodha-staging-worker:17, not bodha-staging-worker:18"


def test_the_command_refuses_an_expected_revision_without_a_service(tmp_path, capsys) -> None:
    saved = tmp_path / "services.json"
    saved.write_text(json.dumps(fixture("services_released.json")), encoding="utf-8")

    assert release.main(["rollout", "--expected", "worker", str(saved)]) == 1

    assert capsys.readouterr().err == "--expected takes service=revision, not worker\n"
