locals {
  bodha_roles = ["execution", "app", "plain", "backup", "deploy", "ses-intake", "ses-receipt", "break-glass"]
  bodha_principals = distinct(concat(
    [for role in local.bodha_roles : "arn:aws:iam::${var.account_id}:role/${var.name}-${role}"],
    ["arn:aws:iam::${var.account_id}:role/aws-service-role/*"],
    var.phi_principals,
  ))
  isolation = var.phi_isolation ? ["on"] : []
  outside_bodha = [
    { test = "StringNotLike", variable = "aws:PrincipalArn", values = local.bodha_principals },
    { test = "Bool", variable = "aws:PrincipalIsAWSService", values = ["false"] },
    { test = "StringEquals", variable = "aws:PrincipalAccount", values = [var.account_id] },
  ]
  isolated_actions = {
    key    = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey*", "kms:ReEncrypt*", "kms:CreateGrant", "kms:Sign"]
    bucket = ["s3:GetObject*", "s3:PutObject*", "s3:DeleteObject*", "s3:RestoreObject", "s3:BypassGovernanceRetention"]
    secret = ["secretsmanager:GetSecretValue", "secretsmanager:PutSecretValue", "secretsmanager:UpdateSecret"]
  }
}

data "aws_iam_policy_document" "secret" {
  statement {
    sid       = "OnlyBodhaReadsSecrets"
    effect    = "Deny"
    actions   = local.isolated_actions.secret
    resources = ["*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    dynamic "condition" {
      for_each = local.outside_bodha
      content {
        test     = condition.value.test
        variable = condition.value.variable
        values   = condition.value.values
      }
    }
  }
}

resource "aws_secretsmanager_secret_policy" "this" {
  for_each   = var.phi_isolation ? toset(local.secret_names) : toset([])
  secret_arn = aws_secretsmanager_secret.this[each.key].arn
  policy     = data.aws_iam_policy_document.secret.json
}
