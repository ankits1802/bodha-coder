resource "aws_cloudwatch_metric_alarm" "audit_chain_broken" {
  alarm_name          = "${var.name}-audit-chain-broken"
  alarm_description   = "The daily check found an access log or activity chain that is broken or was rewritten"
  namespace           = "BodhaCoder"
  metric_name         = "BrokenAuditChains"
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "audit_check_silent" {
  alarm_name          = "${var.name}-audit-check-silent"
  alarm_description   = "The audit chains have not been checked for two days"
  namespace           = "BodhaCoder"
  metric_name         = "BrokenAuditChains"
  statistic           = "SampleCount"
  period              = 86400
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
