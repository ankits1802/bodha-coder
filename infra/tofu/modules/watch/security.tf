variable "key_arns" {
  type = list(string)
}

variable "intake_function" {
  type = string
}

locals {
  key_names = concat(var.key_arns, [for arn in var.key_arns : element(split("/", arn), 1)])

  security_events = {
    source      = [{ prefix = "aws." }]
    detail-type = ["AWS API Call via CloudTrail"]
    detail = {
      "$or" = [
        {
          eventSource       = ["kms.amazonaws.com"]
          eventName         = ["ScheduleKeyDeletion", "DisableKey", "PutKeyPolicy"]
          requestParameters = { keyId = local.key_names }
        },
        {
          eventSource       = ["s3.amazonaws.com"]
          eventName         = ["PutBucketPolicy", "DeleteBucketPolicy", "PutBucketObjectLockConfiguration", "PutBucketVersioning", "PutBucketPublicAccessBlock", "DeleteBucketPublicAccessBlock"]
          requestParameters = { bucketName = [{ prefix = "${var.name}-" }] }
        },
        {
          eventSource       = ["cloudtrail.amazonaws.com"]
          eventName         = ["StopLogging", "DeleteTrail", "UpdateTrail"]
          requestParameters = { name = [{ wildcard = "*${var.name}-trail" }] }
        },
        {
          eventSource       = ["cloudtrail.amazonaws.com"]
          eventName         = ["PutEventSelectors"]
          requestParameters = { trailName = [{ wildcard = "*${var.name}-trail" }] }
        },
        {
          eventSource       = ["ecs.amazonaws.com"]
          eventName         = ["ExecuteCommand"]
          requestParameters = { cluster = [{ wildcard = "*${var.cluster}" }] }
        },
      ]
    }
  }
}

data "aws_iam_policy_document" "alerts" {
  statement {
    sid       = "Alarms"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com", "events.amazonaws.com", "budgets.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [element(split(":", aws_sns_topic.alerts.arn), 4)]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.alerts.json
}

resource "aws_cloudwatch_event_rule" "security" {
  name          = "${var.name}-security-change"
  description   = "A key, bucket, trail or running container of Bodha was changed or opened"
  event_pattern = jsonencode(local.security_events)
}

resource "aws_cloudwatch_event_target" "security" {
  rule = aws_cloudwatch_event_rule.security.name
  arn  = aws_sns_topic.alerts.arn

  input_transformer {
    input_paths = {
      action = "$.detail.eventName"
      actor  = "$.detail.userIdentity.arn"
      time   = "$.detail.eventTime"
    }
    input_template = "\"${var.name}: <action> by <actor> at <time>\""
  }
}

resource "aws_cloudwatch_event_rule" "backup_failed" {
  name        = "${var.name}-backup-failed"
  description = "A backup of the records did not finish"

  event_pattern = jsonencode({
    source      = ["aws.backup"]
    detail-type = ["Backup Job State Change"]
    detail = {
      state           = ["FAILED", "ABORTED", "EXPIRED"]
      backupVaultName = ["${var.name}-records"]
    }
  })
}

resource "aws_cloudwatch_event_target" "backup_failed" {
  rule = aws_cloudwatch_event_rule.backup_failed.name
  arn  = aws_sns_topic.alerts.arn

  input_transformer {
    input_paths    = { state = "$.detail.state", time = "$.time" }
    input_template = "\"${var.name}: a backup of the records ended as <state> at <time>\""
  }
}

resource "aws_cloudwatch_metric_alarm" "intake_function" {
  count               = var.intake_function == "" ? 0 : 1
  alarm_name          = "${var.name}-mail-intake-errors"
  alarm_description   = "The function that receives emailed notes failed"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = var.intake_function }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
