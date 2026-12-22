locals {
  break_glass_image = "public.ecr.aws/docker/library/postgres:17.12-trixie@sha256:1b1eb5b6a5814539681da4115da7c68dba070af277f94e0a771b05d3b2ff4b3a"
  break_glass_ca    = "/tmp/rds-ca.pem"
}

resource "aws_cloudwatch_log_group" "break_glass" {
  name              = "/${var.name}/break-glass"
  retention_in_days = 2557
  kms_key_id        = var.kms_key_arn
}

data "aws_iam_policy_document" "break_glass" {
  statement {
    sid = "ExecSessions"
    actions = [
      "ssmmessages:CreateControlChannel",
      "ssmmessages:CreateDataChannel",
      "ssmmessages:OpenControlChannel",
      "ssmmessages:OpenDataChannel",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "FindSessionLog"
    actions   = ["logs:DescribeLogGroups"]
    resources = ["*"]
  }

  statement {
    sid       = "WriteSessionLog"
    actions   = ["logs:CreateLogStream", "logs:DescribeLogStreams", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.break_glass.arn}:*"]
  }
}

resource "aws_iam_role" "break_glass" {
  name               = "${var.name}-break-glass"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks.json
}

resource "aws_iam_role_policy" "break_glass" {
  name   = "break-glass"
  role   = aws_iam_role.break_glass.id
  policy = data.aws_iam_policy_document.break_glass.json
}

resource "aws_ecs_task_definition" "break_glass" {
  family                   = "${var.name}-break-glass"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.break_glass.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  container_definitions = jsonencode([{
    name            = "psql"
    image           = local.break_glass_image
    essential       = true
    entryPoint      = ["sh", "-c"]
    command         = ["printf '%s\\n' \"$RDS_CA_BUNDLE\" > ${local.break_glass_ca} && exec sleep 3600"]
    linuxParameters = { initProcessEnabled = true }
    environment = [
      { name = "PGHOST", value = var.database_address },
      { name = "PGPORT", value = "5432" },
      { name = "PGDATABASE", value = "bodha" },
      { name = "PGUSER", value = "bodha_breakglass" },
      { name = "PGSSLMODE", value = "verify-full" },
      { name = "PGSSLROOTCERT", value = local.break_glass_ca },
      { name = "RDS_CA_BUNDLE", value = trimspace(file("${path.module}/rds-ca-${var.region}.pem")) },
    ]
    secrets = [{ name = "PGPASSWORD", valueFrom = var.secret_arns["break-glass-database-password"] }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.break_glass.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "task"
      }
    }
  }])
}
