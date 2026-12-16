from __future__ import annotations

import json

import botocore.session
import pytest
from botocore.validate import validate_parameters

from tests.infra.deploy_release import fixture, release

COMMIT = "5d0c9a3e8f7b6a5c4d3e2f1a0b9c8d7e6f5a4b3c"
IMAGE = f"123456789012.dkr.ecr.us-east-1.amazonaws.com/bodha-staging-api:{COMMIT}"
UNCHANGED = ("image", "environment")


def _planned() -> dict:
    return release.registration(fixture("task_definition_api.json"), "api", IMAGE, COMMIT)


def _ecs():
    return botocore.session.get_session().get_service_model("ecs")


def _cli(*arguments: str) -> int:
    return release.main(["task-definition", "--image", IMAGE, "--app-version", COMMIT, *arguments])


def test_the_new_revision_keeps_every_field_of_the_live_one_that_registration_accepts() -> None:
    assert sorted(_planned()) == [
        "containerDefinitions",
        "cpu",
        "enableFaultInjection",
        "ephemeralStorage",
        "executionRoleArn",
        "family",
        "memory",
        "networkMode",
        "placementConstraints",
        "requiresCompatibilities",
        "runtimePlatform",
        "taskRoleArn",
        "volumes",
    ]


def test_volumes_storage_and_sizes_are_carried_over_unchanged() -> None:
    planned = _planned()

    assert planned["volumes"] == [{"name": "scratch", "host": {}}]
    assert planned["ephemeralStorage"] == {"sizeInGiB": 30}
    assert (planned["cpu"], planned["memory"]) == ("256", "1024")
    assert planned["runtimePlatform"] == {"cpuArchitecture": "X86_64", "operatingSystemFamily": "LINUX"}
    container = planned["containerDefinitions"][0]
    assert container["mountPoints"] == [{"sourceVolume": "scratch", "containerPath": "/tmp", "readOnly": False}]
    assert container["readonlyRootFilesystem"] is True
    assert container["stopTimeout"] == 30


def test_only_the_image_and_app_version_of_the_released_container_change() -> None:
    live = fixture("task_definition_api.json")["taskDefinition"]["containerDefinitions"][0]
    container = _planned()["containerDefinitions"][0]

    assert container["image"] == IMAGE
    assert container["environment"] == [
        {"name": "APP_ENVIRONMENT", "value": "production"},
        {"name": "WEB_CONCURRENCY", "value": "1"},
        {"name": "APP_VERSION", "value": COMMIT},
    ]
    kept = {key: value for key, value in container.items() if key not in UNCHANGED}
    assert kept == {key: value for key, value in live.items() if key not in UNCHANGED}


def test_a_container_without_environment_is_given_app_version() -> None:
    live = {"family": "bodha-staging-bootstrap", "containerDefinitions": [{"name": "bootstrap", "image": "old"}]}

    assert release.registration(live, "bootstrap", IMAGE, COMMIT) == {
        "family": "bodha-staging-bootstrap",
        "containerDefinitions": [
            {"name": "bootstrap", "image": IMAGE, "environment": [{"name": "APP_VERSION", "value": COMMIT}]}
        ],
    }


def test_other_containers_of_the_task_are_left_as_they_are() -> None:
    sidecar = {"name": "collector", "image": "collector:1", "environment": [{"name": "APP_VERSION", "value": "1"}]}
    live = {"family": "bodha-staging-api", "containerDefinitions": [{"name": "api", "image": "old"}, sidecar]}

    planned = release.registration(live, "api", IMAGE, COMMIT)

    assert planned["containerDefinitions"][1] == {
        "name": "collector",
        "image": "collector:1",
        "environment": [{"name": "APP_VERSION", "value": "1"}],
    }


def test_a_family_without_the_named_container_is_refused() -> None:
    with pytest.raises(release.ReleaseError, match="^bodha-staging-api has no container named worker$"):
        release.registration(fixture("task_definition_api.json"), "worker", IMAGE, COMMIT)


def test_the_bare_task_definition_and_the_whole_response_plan_the_same_revision() -> None:
    bare = fixture("task_definition_api.json")["taskDefinition"]

    assert release.registration(bare, "api", IMAGE, COMMIT) == _planned()


def test_planning_leaves_the_live_definition_as_it_was() -> None:
    live = fixture("task_definition_api.json")

    release.registration(live, "api", IMAGE, COMMIT)

    assert live == fixture("task_definition_api.json")


def test_the_dropped_fields_are_exactly_those_ecs_returns_but_registration_does_not_take() -> None:
    returned = set(_ecs().shape_for("TaskDefinition").members)
    accepted = set(_ecs().operation_model("RegisterTaskDefinition").input_shape.members)

    assert returned - accepted == release.READ_ONLY_FIELDS
    assert len(release.READ_ONLY_FIELDS) == 9


def test_ecs_accepts_the_planned_revision() -> None:
    validate_parameters(_planned(), _ecs().operation_model("RegisterTaskDefinition").input_shape)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_the_command_plans_from_a_saved_description(tmp_path, capsys, encoding) -> None:
    saved = tmp_path / "api.live.json"
    saved.write_text(json.dumps(fixture("task_definition_api.json")), encoding=encoding)

    assert _cli("--container", "api", str(saved)) == 0

    printed = json.loads(capsys.readouterr().out)
    assert printed["family"] == "bodha-staging-api"
    assert printed["containerDefinitions"][0]["image"] == IMAGE
    assert "revision" not in printed


def test_the_command_names_a_missing_container(tmp_path, capsys) -> None:
    saved = tmp_path / "api.live.json"
    saved.write_text(json.dumps(fixture("task_definition_api.json")), encoding="utf-8")

    assert _cli("--container", "web", str(saved)) == 1

    assert capsys.readouterr().err == "bodha-staging-api has no container named web\n"
