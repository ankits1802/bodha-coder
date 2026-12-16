locals {
  reading_capacity = var.spot_reading ? "FARGATE_SPOT" : "FARGATE"
  services = {
    api    = { group = var.security_groups.api, target = aws_lb_target_group.api.arn, port = 8000, capacity = "FARGATE" }
    worker = { group = var.security_groups.worker, target = null, port = null, capacity = "FARGATE" }
    web    = { group = var.security_groups.web, target = aws_lb_target_group.web.arn, port = 3000, capacity = "FARGATE" }
  }
}

resource "aws_ecs_cluster" "this" {
  name = var.name

  setting {
    name  = "containerInsights"
    value = "disabled"
  }

  configuration {
    execute_command_configuration {
      logging = "OVERRIDE"

      log_configuration {
        cloud_watch_log_group_name     = aws_cloudwatch_log_group.break_glass.name
        cloud_watch_encryption_enabled = true
      }
    }
  }
}

resource "aws_ecs_cluster_capacity_providers" "this" {
  cluster_name       = aws_ecs_cluster.this.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]
}

resource "aws_ecs_service" "this" {
  for_each                           = local.services
  name                               = each.key
  cluster                            = aws_ecs_cluster.this.id
  task_definition                    = aws_ecs_task_definition.this[each.key].arn
  desired_count                      = var.desired_counts[each.key]
  deployment_minimum_healthy_percent = each.value.target == null ? 0 : 100
  deployment_maximum_percent         = each.value.target == null ? 100 : 200
  availability_zone_rebalancing      = each.value.target == null ? "DISABLED" : "ENABLED"
  health_check_grace_period_seconds  = each.value.target == null ? null : 60
  enable_execute_command             = false
  propagate_tags                     = "SERVICE"
  force_new_deployment               = true

  capacity_provider_strategy {
    capacity_provider = each.value.capacity
    weight            = 1
  }

  network_configuration {
    subnets          = var.public_subnet_ids
    security_groups  = [each.value.group]
    assign_public_ip = true
  }

  dynamic "load_balancer" {
    for_each = each.value.target == null ? [] : [1]

    content {
      target_group_arn = each.value.target
      container_name   = each.key
      container_port   = each.value.port
    }
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [task_definition]
  }

  depends_on = [aws_ecs_cluster_capacity_providers.this, aws_lb_listener_rule.api]
}

resource "aws_ecs_service" "reader" {
  name                               = "reader"
  cluster                            = aws_ecs_cluster.this.id
  task_definition                    = aws_ecs_task_definition.this["reader"].arn
  desired_count                      = 0
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100
  availability_zone_rebalancing      = "DISABLED"
  enable_execute_command             = false
  propagate_tags                     = "SERVICE"
  force_new_deployment               = true

  capacity_provider_strategy {
    capacity_provider = local.reading_capacity
    weight            = 1
  }

  network_configuration {
    subnets          = var.public_subnet_ids
    security_groups  = [var.security_groups.worker]
    assign_public_ip = true
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }

  depends_on = [aws_ecs_cluster_capacity_providers.this]
}

moved {
  from = aws_ecs_service.this["reader"]
  to   = aws_ecs_service.reader
}
