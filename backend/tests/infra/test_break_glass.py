from __future__ import annotations

import re

from tests.infra.tofu import TOFU, data, local_value, read, resource

BREAK_GLASS = "modules/app/break_glass.tf"
PARAMETER = re.compile(r'parameter \{\s*name\s*= "([^"]+)"\s*value\s*= "([^"]*)"\s*(?:apply_method = "([^"]+)"\s*)?\}')


def test_exec_sessions_are_logged_in_full_to_an_encrypted_group_kept_seven_years() -> None:
    cluster = resource(read("modules/app/services.tf"), "aws_ecs_cluster", "this")
    group = resource(read(BREAK_GLASS), "aws_cloudwatch_log_group", "break_glass")

    assert 'logging = "OVERRIDE"' in cluster
    assert "cloud_watch_log_group_name     = aws_cloudwatch_log_group.break_glass.name" in cluster
    assert "cloud_watch_encryption_enabled = true" in cluster
    assert re.search(r"retention_in_days = 2557\n", group)
    assert re.search(r"kms_key_id\s+= var\.kms_key_arn(?:\n|$)", group)


def test_the_break_glass_task_signs_in_as_the_audited_person_role_and_checks_the_certificate() -> None:
    task = resource(read(BREAK_GLASS), "aws_ecs_task_definition", "break_glass")

    assert "task_role_arn            = aws_iam_role.break_glass.arn" in task
    assert '{ name = "PGUSER", value = "bodha_breakglass" }' in task
    assert '{ name = "PGSSLMODE", value = "verify-full" }' in task
    assert '{ name = "PGSSLROOTCERT", value = local.break_glass_ca }' in task
    assert 'secrets = [{ name = "PGPASSWORD", valueFrom = var.secret_arns["break-glass-database-password"] }]' in task
    assert (TOFU / "modules" / "app" / "rds-ca-us-east-1.pem").read_text(encoding="ascii").count(
        "BEGIN CERTIFICATE"
    ) == 3


def test_the_release_and_the_deploy_role_never_reach_the_break_glass_task() -> None:
    tasks = local_value(read("modules/app/tasks.tf"), "tasks")
    interface = read("modules/app/interface.tf")

    assert set(re.findall(r"^    ([a-z_]+) = \{$", tasks, re.MULTILINE)) == {
        "api",
        "worker",
        "reader",
        "migrate",
        "bootstrap",
        "web",
    }
    role_arns = interface[interface.index('output "role_arns"') :]
    assert "break_glass" not in role_arns[: role_arns.index("\n}\n")]


def test_the_break_glass_role_only_opens_exec_channels_and_writes_its_session_log() -> None:
    policy = data(read(BREAK_GLASS), "aws_iam_policy_document", "break_glass")

    assert set(re.findall(r'"((?:ssmmessages|logs):\w+)"', policy)) == {
        "ssmmessages:CreateControlChannel",
        "ssmmessages:CreateDataChannel",
        "ssmmessages:OpenControlChannel",
        "ssmmessages:OpenDataChannel",
        "logs:DescribeLogGroups",
        "logs:CreateLogStream",
        "logs:DescribeLogStreams",
        "logs:PutLogEvents",
    }
    assert 'resources = ["${aws_cloudwatch_log_group.break_glass.arn}:*"]' in policy


def test_the_database_logs_connections_and_loads_pgaudit_at_the_next_reboot() -> None:
    parameters = {
        name: (value, method)
        for name, value, method in PARAMETER.findall(
            resource(read("modules/data/database.tf"), "aws_db_parameter_group", "this")
        )
    }

    assert parameters["shared_preload_libraries"] == ("pg_stat_statements,pgaudit", "pending-reboot")
    assert parameters["log_connections"] == ("1", "pending-reboot")
    assert parameters["log_disconnections"] == ("1", "pending-reboot")


def test_the_database_log_goes_to_an_encrypted_group_kept_as_long_as_the_records() -> None:
    database = read("modules/data/database.tf")
    group = resource(database, "aws_cloudwatch_log_group", "database")
    instance = resource(database, "aws_db_instance", "this")

    assert 'name              = "/aws/rds/instance/${var.name}/postgresql"' in group
    assert "retention_in_days = var.retention_days" in group
    assert "kms_key_id        = aws_kms_key.this.arn" in group
    assert 'enabled_cloudwatch_logs_exports = ["postgresql"]' in instance
    assert "depends_on = [aws_cloudwatch_log_group.database]" in instance


def test_cloudwatch_logs_may_use_the_data_key_for_bodha_log_groups_only() -> None:
    storage = read("modules/data/storage.tf")
    policy = data(storage, "aws_iam_policy_document", "data_key")

    assert 'identifiers = ["logs.${data.aws_region.current.region}.amazonaws.com"]' in policy
    assert 'variable = "kms:EncryptionContext:aws:logs:arn"' in policy
    assert re.findall(r'"arn:aws:logs:[^"]+:log-group:([^"]+)"', policy) == [
        "/${var.name}/*",
        "/aws/rds/instance/${var.name}/*",
    ]
    assert "policy                  = data.aws_iam_policy_document.data_key.json" in resource(
        storage, "aws_kms_key", "this"
    )
