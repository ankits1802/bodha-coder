from __future__ import annotations

import re

from tests.infra.tofu import local_value, module, read, variable

TASKS = "modules/app/tasks.tf"


def _secret_names(expression: str) -> set[str]:
    return set(re.findall(r'name = "([A-Z_]+)"', expression))


def test_the_app_tasks_connect_as_the_runtime_role_whatever_the_tfvars_say() -> None:
    tasks = read(TASKS)

    assert "var.runtime_database" not in tasks
    assert (
        local_value(tasks, "runtime_database")
        == '[{ name = "DATABASE_URL", valueFrom = var.secret_arns["runtime-database-url"] }]'
    )
    assert local_value(tasks, "shared_secrets").startswith("concat(local.runtime_database, ")
    assert 'variable "runtime_database"' not in read("modules/app/interface.tf")
    assert 'variable "runtime_database"' not in read("envs/production/interface.tf")


def test_migrate_holds_the_owner_url_the_runtime_password_and_the_secret_key_only() -> None:
    migration = local_value(read(TASKS), "migration_secrets")

    assert _secret_names(migration) == {"DATABASE_URL", "MIGRATION_DATABASE_URL", "RUNTIME_DATABASE_PASSWORD"}
    assert migration.endswith("], local.secret_key)")
    assert (
        local_value(read(TASKS), "secret_key") == '[{ name = "SECRET_KEY", valueFrom = var.secret_arns["secret-key"] }]'
    )


def test_bootstrap_holds_the_runtime_url_the_secret_key_and_its_own_account_only() -> None:
    tasks = read(TASKS)
    bootstrap = tasks[tasks.index("    bootstrap = {") : tasks.index("    web = {")]

    assert "secrets = concat(local.runtime_database, local.secret_key, [" in bootstrap
    assert _secret_names(bootstrap) == {"BOOTSTRAP_HQ_EMAIL", "BOOTSTRAP_HQ_PASSWORD"}


def test_production_hands_the_runtime_password_version_to_the_data_module() -> None:
    declared = variable(read("envs/production/interface.tf"), "runtime_password_version")

    assert re.search(r"type\s+= number", declared)
    assert re.search(r"default = 1\b", declared)
    assert re.search(
        r"runtime_password_version\s+= var\.runtime_password_version\n", module(read("envs/production/main.tf"), "data")
    )
