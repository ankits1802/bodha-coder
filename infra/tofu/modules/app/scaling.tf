locals {
  reader_scaling = var.reader_max > 0 ? 1 : 0
  queue_metrics  = { queued = "QueuedAnalyses", running = "RunningAnalyses" }
}

resource "aws_appautoscaling_target" "reader" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.this.name}/${aws_ecs_service.reader.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = 0
  max_capacity       = var.reader_max
}

moved {
  from = aws_appautoscaling_target.reader[0]
  to   = aws_appautoscaling_target.reader
}

resource "aws_appautoscaling_policy" "reader_out" {
  count              = local.reader_scaling
  name               = "${var.name}-reader-out"
  policy_type        = "StepScaling"
  service_namespace  = aws_appautoscaling_target.reader.service_namespace
  resource_id        = aws_appautoscaling_target.reader.resource_id
  scalable_dimension = aws_appautoscaling_target.reader.scalable_dimension

  step_scaling_policy_configuration {
    adjustment_type         = "ChangeInCapacity"
    cooldown                = 300
    metric_aggregation_type = "Maximum"

    step_adjustment {
      metric_interval_lower_bound = 0
      scaling_adjustment          = 1
    }
  }
}

resource "aws_appautoscaling_policy" "reader_in" {
  count              = local.reader_scaling
  name               = "${var.name}-reader-in"
  policy_type        = "StepScaling"
  service_namespace  = aws_appautoscaling_target.reader.service_namespace
  resource_id        = aws_appautoscaling_target.reader.resource_id
  scalable_dimension = aws_appautoscaling_target.reader.scalable_dimension

  step_scaling_policy_configuration {
    adjustment_type         = "ExactCapacity"
    cooldown                = 600
    metric_aggregation_type = "Maximum"

    step_adjustment {
      metric_interval_upper_bound = 0
      scaling_adjustment          = 0
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "reader_wanted" {
  count               = local.reader_scaling
  alarm_name          = "${var.name}-reader-wanted"
  alarm_description   = "Notes have waited two minutes while the worker reads all it can, so a reader starts"
  namespace           = "BodhaCoder"
  metric_name         = local.queue_metrics.queued
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_appautoscaling_policy.reader_out[0].arn]
}

resource "aws_cloudwatch_metric_alarm" "reader_idle" {
  count               = local.reader_scaling
  alarm_name          = "${var.name}-reader-idle"
  alarm_description   = "Nothing has been queued or read for 15 minutes, so the readers stop"
  evaluation_periods  = 15
  threshold           = 0
  comparison_operator = "LessThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_appautoscaling_policy.reader_in[0].arn]

  metric_query {
    id          = "reading"
    expression  = "queued + running"
    return_data = true
  }

  dynamic "metric_query" {
    for_each = local.queue_metrics

    content {
      id = metric_query.key

      metric {
        namespace   = "BodhaCoder"
        metric_name = metric_query.value
        stat        = "Maximum"
        period      = 60
      }
    }
  }
}
