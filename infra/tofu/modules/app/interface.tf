variable "name" {
  type = string
}

variable "environment" {
  type = string
}

variable "account_id" {
  type = string
}

variable "region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "vpc_cidr" {
  type = string
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "security_groups" {
  type = map(string)
}

variable "bucket_name" {
  type = string
}

variable "bucket_arn" {
  type = string
}

variable "database_address" {
  type = string
}

variable "edge_https" {
  type = bool
}

variable "database_tls_verify" {
  type = bool
}

variable "signing_key_arn" {
  type = string
}

variable "kms_key_arn" {
  type = string
}

variable "secret_arns" {
  type = map(string)
}

variable "ses_identity_arns" {
  type = list(string)
}

variable "ses_configuration_set" {
  type = string
}

variable "mail_from" {
  type = string
}

variable "gemini_backend" {
  type = string
}

variable "image_tag" {
  type = string
}

variable "desired_counts" {
  type = map(number)

  validation {
    condition     = alltrue([for name in ["api", "worker", "web"] : contains(keys(var.desired_counts), name)])
    error_message = "desired_counts names a task count for api, worker and web; the reader's count follows the queue."
  }
}

variable "reader_max" {
  type = number

  validation {
    condition     = var.reader_max >= 0 && floor(var.reader_max) == var.reader_max
    error_message = "reader_max is a whole number of reader tasks, 0 or more."
  }
}

variable "spot_reading" {
  type = bool
}

variable "public_url" {
  type = string
}

variable "billing" {
  type = object({
    stripe                      = bool
    stripe_portal_configuration = string
    paypal_client_id            = string
    paypal_webhook_id           = string
    paypal_environment          = string
  })
}

variable "sms_origination_number" {
  type = string
}

variable "site_host" {
  type = string
}

variable "site_ready" {
  type = bool
}

variable "admin_host" {
  type = string
}

variable "admin_ready" {
  type = bool
}

variable "google_client_id" {
  type = string
}

variable "microsoft_client_id" {
  type = string
}

variable "yahoo_client_id" {
  type = string
}

variable "google_picker_app_id" {
  type = string
}

variable "google_drive_redirect_uri" {
  type    = string
  default = ""
}

variable "specialty_presets" {
  type    = string
  default = ""
}

variable "email_intake_domain" {
  type = string
}

variable "email_intake_bucket" {
  type    = string
  default = ""
}

variable "email_intake_arn" {
  type    = string
  default = ""
}

output "app_url" {
  value = local.app_url
}

output "backend_url" {
  value = "https://${aws_cloudfront_distribution.this.domain_name}"
}

output "edge_host" {
  value = aws_cloudfront_distribution.this.domain_name
}

output "site_records" {
  value = var.site_host == "" ? [] : concat(
    [for option in aws_acm_certificate.site[0].domain_validation_options : { name = trimsuffix(option.resource_record_name, "."), type = option.resource_record_type, value = trimsuffix(option.resource_record_value, ".") }],
    [{ name = var.site_host, type = "CNAME", value = aws_cloudfront_distribution.this.domain_name }],
    var.admin_host == "" ? [] : [for option in aws_acm_certificate.edge[0].domain_validation_options : { name = trimsuffix(option.resource_record_name, "."), type = option.resource_record_type, value = trimsuffix(option.resource_record_value, ".") }],
    var.admin_host == "" ? [] : [{ name = var.admin_host, type = "CNAME", value = aws_cloudfront_distribution.this.domain_name }],
  )
}

output "cluster" {
  value = aws_ecs_cluster.this.name
}

output "repositories" {
  value = { for key, repo in aws_ecr_repository.this : key => repo.repository_url }
}

output "repository_arns" {
  value = [for repo in aws_ecr_repository.this : repo.arn]
}

output "log_groups" {
  value = { for key, group in aws_cloudwatch_log_group.this : key => group.name }
}

output "task_families" {
  value = { for key, task in aws_ecs_task_definition.this : key => task.family }
}

output "service_arns" {
  value = concat([for service in aws_ecs_service.this : service.id], [aws_ecs_service.reader.id])
}

output "role_arns" {
  value = [aws_iam_role.execution.arn, aws_iam_role.app.arn, aws_iam_role.plain.arn]
}

output "load_balancer" {
  value = { arn_suffix = aws_lb.this.arn_suffix, api = aws_lb_target_group.api.arn_suffix, web = aws_lb_target_group.web.arn_suffix }
}
