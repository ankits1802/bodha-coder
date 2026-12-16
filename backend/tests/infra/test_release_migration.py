from __future__ import annotations

import json

import pytest

from tests.infra.deploy_release import fixture, release

TASK = "arn:aws:ecs:us-east-1:123456789012:task/bodha-staging/0f1e2d3c4b5a69788796a5b4c3d2e1f0"
EXITED = "EssentialContainerExited; Essential container in task exited"
CAPACITY = "Capacity is unavailable at this time. Please try again later or in a different availability zone"
NOT_STOPPED = ["PROVISIONING", "PENDING", "ACTIVATING", "RUNNING", "DEACTIVATING", "STOPPING", "DEPROVISIONING"]


def _task(**changes: object) -> dict:
    described = fixture("migrate_task.json")
    described["tasks"][0].update(changes)
    return described


def _not_stopped(status: str) -> dict:
    described = _task(lastStatus=status, desiredStatus="RUNNING")
    container = described["tasks"][0]["containers"][0]
    container.pop("exitCode")
    container["lastStatus"] = status
    return described


def test_a_migrate_task_that_exited_with_zero_has_succeeded() -> None:
    assert release.migration_state(fixture("migrate_task.json")) == ("succeeded", TASK)


@pytest.mark.parametrize("status", NOT_STOPPED)
def test_a_migrate_task_that_has_not_stopped_is_still_running(status: str) -> None:
    assert release.migration_state(_not_stopped(status)) == ("running", TASK)


def test_a_migrate_task_that_exited_with_an_error_names_its_exit_code_and_reason() -> None:
    described = _task()
    described["tasks"][0]["containers"][0]["exitCode"] = 1

    with pytest.raises(release.ReleaseError) as raised:
        release.migration_state(described)

    assert str(raised.value) == f"The migrate task {TASK} stopped with exit code 1: {EXITED}"


def test_a_migrate_task_that_never_started_names_why() -> None:
    described = _task(stopCode="TaskFailedToStart", stoppedReason="ResourceInitializationError: unable to pull secrets")
    container = described["tasks"][0]["containers"][0]
    container.pop("exitCode")
    container["reason"] = "CannotPullContainerError: pull access denied"

    with pytest.raises(release.ReleaseError) as raised:
        release.migration_state(described)

    assert str(raised.value) == (
        f"The migrate task {TASK} stopped without an exit code: TaskFailedToStart; "
        "ResourceInitializationError: unable to pull secrets; CannotPullContainerError: pull access denied"
    )


def test_a_run_that_started_no_task_names_the_failure_ecs_gave() -> None:
    with pytest.raises(release.ReleaseError) as raised:
        release.migration_state({"tasks": [], "failures": [{"reason": CAPACITY}]})

    assert str(raised.value) == f"ECS gave 0 migrate tasks instead of one ({CAPACITY})"


def test_a_run_that_started_no_task_and_gave_no_failure_says_so() -> None:
    with pytest.raises(release.ReleaseError, match=r"^ECS gave 0 migrate tasks instead of one \(no failure given\)$"):
        release.migration_state({"tasks": [], "failures": []})


def test_the_command_prints_the_state_and_the_task(tmp_path, capsys) -> None:
    saved = tmp_path / "migration.json"
    saved.write_text(json.dumps(fixture("migrate_task.json")), encoding="utf-8")

    assert release.main(["migration", str(saved)]) == 0

    assert capsys.readouterr().out == f"succeeded {TASK}\n"


def test_the_command_fails_with_the_reason_when_the_migration_failed(tmp_path, capsys) -> None:
    described = _task()
    described["tasks"][0]["containers"][0]["exitCode"] = 2
    saved = tmp_path / "migration.json"
    saved.write_text(json.dumps(described), encoding="utf-8")

    assert release.main(["migration", str(saved)]) == 1

    assert capsys.readouterr().err == f"The migrate task {TASK} stopped with exit code 2: {EXITED}\n"
