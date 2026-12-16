variable "account_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}

variable "github_subject_prefix" {
  type    = string
  default = "repo:CHARTMATE-APP@294807646/bodha-coder@1474397206"
}

variable "alert_email" {
  type = string
}

variable "hq_email" {
  type = string
}

variable "mail_from_address" {
  type    = string
  default = ""
}

variable "gemini_backend" {
  type    = string
  default = "developer"

  validation {
    condition     = contains(["developer"], var.gemini_backend)
    error_message = "Only the developer backend is wired on AWS; vertex needs Google Cloud workload identity first."
  }
}

variable "public_url" {
  type    = string
  default = ""
}

variable "domain_name" {
  type    = string
  default = ""
}

variable "domain_live" {
  type    = bool
  default = false

  validation {
    condition     = !var.domain_live || var.domain_name != ""
    error_message = "domain_live needs domain_name."
  }
}

variable "billing" {
  type = object({
    stripe                      = bool
    stripe_portal_configuration = optional(string, "")
    paypal_client_id            = optional(string, "")
    paypal_webhook_id           = optional(string, "")
    paypal_environment          = optional(string, "sandbox")
  })
  default = { stripe = false }

  validation {
    condition     = contains(["sandbox", "live"], var.billing.paypal_environment)
    error_message = "paypal_environment is sandbox or live."
  }
}

variable "phi_isolation" {
  type = bool
}

variable "operator_arns" {
  type    = list(string)
  default = []

  validation {
    condition     = alltrue([for arn in var.operator_arns : can(regex("^arn:aws:iam::[0-9]{12}:(user|role)/", arn))])
    error_message = "operator_arns holds IAM user or role ARNs."
  }
}

variable "edge_https" {
  type = bool
}

variable "database_tls_verify" {
  type = bool
}

variable "runtime_password_version" {
  type    = number
  default = 1
}

variable "admin_subdomain" {
  type    = string
  default = ""
}

variable "admin_live" {
  type    = bool
  default = false

  validation {
    condition     = !var.admin_live || var.admin_subdomain != ""
    error_message = "admin_live needs admin_subdomain."
  }
}

variable "domain_mail_live" {
  type    = bool
  default = false

  validation {
    condition     = !var.domain_mail_live || var.domain_name != ""
    error_message = "domain_mail_live needs domain_name."
  }
}

variable "sms_origination_number" {
  type    = string
  default = ""

  validation {
    condition     = var.sms_origination_number == "" || can(regex("^[+]1[0-9]{10}$", var.sms_origination_number))
    error_message = "sms_origination_number is a US number in E.164 form, such as +18885550100."
  }
}

variable "google_client_id" {
  type    = string
  default = ""
}

variable "microsoft_client_id" {
  type    = string
  default = ""
}

variable "yahoo_client_id" {
  type    = string
  default = ""
}

variable "google_picker_app_id" {
  type    = string
  default = ""

  validation {
    condition     = can(regex("^[0-9]*$", var.google_picker_app_id))
    error_message = "google_picker_app_id is the Google Cloud project number, digits only."
  }
}

variable "google_drive_redirect_uri" {
  type    = string
  default = ""

  validation {
    condition     = contains(["", "postmessage"], var.google_drive_redirect_uri) || startswith(var.google_drive_redirect_uri, "https://")
    error_message = "google_drive_redirect_uri is empty (the origin of the app's address), postmessage, or an https origin."
  }
}

variable "email_intake_subdomain" {
  type    = string
  default = ""

  validation {
    condition     = var.email_intake_subdomain == "" || can(regex("^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$", var.email_intake_subdomain))
    error_message = "email_intake_subdomain is one DNS label, such as intake."
  }
}

variable "email_intake_live" {
  type    = bool
  default = false

  validation {
    condition     = !var.email_intake_live || (var.email_intake_subdomain != "" && var.domain_name != "")
    error_message = "email_intake_live needs domain_name and email_intake_subdomain."
  }
}

variable "sentry_dsn" {
  type    = string
  default = ""

  validation {
    condition     = var.sentry_dsn == "" || can(regex("^https://[0-9a-f]+@[a-z0-9.-]+(:[0-9]+)?/[0-9]+$", var.sentry_dsn))
    error_message = "sentry_dsn is the https DSN of the Python Sentry project."
  }
}

variable "web_sentry_dsn" {
  type    = string
  default = ""

  validation {
    condition     = var.web_sentry_dsn == "" || can(regex("^https://[0-9a-f]+@[a-z0-9.-]+(:[0-9]+)?/[0-9]+$", var.web_sentry_dsn))
    error_message = "web_sentry_dsn is the https DSN of the Next.js Sentry project."
  }
}

variable "image_tag" {
  type    = string
  default = "bootstrap"
}

variable "monthly_budget" {
  type    = number
  default = 100
}

variable "database_password_version" {
  type    = number
  default = 1
}

variable "reader_max" {
  type    = number
  default = 1

  validation {
    condition     = var.reader_max >= 0 && 2 * 15 + 23 + 16 * var.reader_max + 1 + 5 <= var.database_max_connections
    error_message = "reader_max readers must fit database_max_connections during a release: 30 for two api tasks, 23 for the worker, 16 a reader, one break-glass session and the 5 RDS reserves, so 79 or 80 allows one reader."
  }
}

variable "spot_reading" {
  type    = bool
  default = true
}

variable "database_max_connections" {
  type    = number
  default = 80

  validation {
    condition     = var.database_max_connections >= 75
    error_message = "database_max_connections is SHOW max_connections; it must hold 69 task connections during a release, one break-glass session and the 5 RDS reserves."
  }
}

output "app_url" {
  value = module.app.app_url
}

output "backend_url" {
  value = module.app.backend_url
}

output "dns_records" {
  value = concat(module.app.site_records, module.data.mail_records, flatten(module.intake[*].dns_records))
}

output "email_intake" {
  value = one([for intake in module.intake : {
    domain    = local.intake_host
    live      = var.email_intake_live
    function  = intake.function_name
    rule_set  = intake.rule_set_name
    mx_record = intake.dns_records[0]
  }])
}

output "deploy" {
  value = {
    AWS_REGION          = var.region
    AWS_DEPLOY_ROLE_ARN = module.deploy.role_arn
    ECS_CLUSTER         = module.app.cluster
    ECR_API_REPOSITORY  = module.app.repositories["api"]
    ECR_WEB_REPOSITORY  = module.app.repositories["web"]
    TASK_FAMILY_PREFIX  = "${local.name}-"
    TASK_SUBNETS        = join(",", module.network.public_subnet_ids)
    TASK_SECURITY_GROUP = module.network.security_groups.worker
  }
}
