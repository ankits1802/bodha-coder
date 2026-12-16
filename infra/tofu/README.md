# Infrastructure

OpenTofu 1.13.10. Account-specific values never enter the repository: each stack reads them from a
gitignored `*.auto.tfvars`, and the state bucket from a gitignored `backend.hcl`.

| Stack | Holds | State |
|---|---|---|
| `bootstrap` | the state bucket and the operator's `bodha-staging-edge` policy | `bootstrap/terraform.tfstate` in the state bucket |
| `envs/production` | network, data, app, email intake, alarms, uptime check and the GitHub deploy role | `production/terraform.tfstate` |

`envs/production` is production, although AWS names keep the `bodha-staging` prefix
([0025](../../docs/decisions/0025-staging-on-aws.md)). What it builds, against the reference design:
[docs/DEPLOY.md](../../docs/DEPLOY.md#what-opentofu-builds-today); the system it runs:
[docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md#system-context).

| Module | Builds |
|---|---|
| `modules/network` | the VPC across two zones, public and private subnets, the S3 gateway endpoint, the security groups |
| `modules/data` | the data and signing KMS keys, the documents bucket with Object Lock, RDS, the secrets, the SES identities, the backup vault and plan, CloudTrail |
| `modules/app` | ECR, the task roles, task definitions, the break-glass task and its exec session log, the ECS cluster and services, the internal load balancer, CloudFront and its certificates |
| `modules/intake` | the inbound mail bucket, the email intake function and the SES receipt rule set |
| `modules/watch` | the alerts topic, alarms, dashboard, budget and the Route 53 health check |
| `modules/deploy` | the GitHub OIDC provider and the deploy role |

## Rolling out a change

Every service ignores its task definition in OpenTofu, and a release copies each family's newest revision with the
release's image. So an apply that changes a task definition (a setting, a secret's name, `BACKEND_URL`) takes effect
only when `deploy.yml` runs again: re-run it for the current SHA (Actions, the last Deploy run, Re-run all jobs). A
forced new deployment restarts the revision the last release registered and does not pick up such a change; use it
only when a secret's value changed under the same ARN, such as a password rotation. Never point a service at
OpenTofu's newest revision directly: its image is the `image_tag` placeholder.

## First run

1. `bootstrap/bootstrap.auto.tfvars`: `account_id`, `operator_user`. With a temporary
   `backend_override.tf` (`terraform { backend "local" {} }`): `tofu init`, `tofu apply`. Then delete
   the override, write `backend.hcl` (`bucket = "bodha-tofu-state-<account>"`) and run
   `tofu init -migrate-state -backend-config=backend.hcl`.
2. `envs/production/production.auto.tfvars`: `account_id`, `alert_email`, `hq_email`, optionally
   `mail_from_address` and `domain_name`. `tofu init -backend-config=../../bootstrap/backend.hcl`,
   `tofu plan -out=review.tfplan`, review, `tofu apply review.tfplan`.
3. Copy the `deploy` output into the CHARTMATE-APP repository variables
   (`gh variable set NAME --body VALUE --repo CHARTMATE-APP/bodha-coder`) and create its `production`
   environment with a deployment branch rule that allows `main` only; the next push to `main` releases. The deploy
   role trusts only a job in the `production` environment running on `refs/heads/main`, so a workflow run from any
   other branch is refused by AWS even if the environment would let it in.
4. Create the first HQ user once: run the `bodha-staging-bootstrap` task with the deploy subnets and
   security group; read the password with
   `aws secretsmanager get-secret-value --secret-id bodha/staging/bootstrap-hq`.

## Domain

1. Set `domain_name` (for example `bodhaai.co`) and apply. `tofu output dns_records` lists the
   certificate validation CNAME, the `www` CNAME to CloudFront, three DKIM CNAMEs and the MAIL FROM
   MX and TXT records. Add them at the DNS host, leaving existing mail records alone, and forward the
   apex to `https://www.<domain>`.
2. When `aws acm describe-certificate` reports `ISSUED` and `aws sesv2 get-email-identity` reports
   DKIM `SUCCESS`, set `domain_live = true` (the site) and `domain_mail_live = true` (the sender;
   it can follow later) and apply, then add
   `https://www.<domain>/api/auth/<provider>/callback` to each sign-in provider and re-run `deploy.yml` for the
   current SHA, so the services run the new task definitions (`APP_URL`, the legal links, `SITE_URL`).

## Google Drive

Create the Secrets Manager entry `bodha/staging/google-picker-api-key` by hand first (a plain string; tofu only
reads it), then set `google_picker_app_id` to the Cloud project number and apply. Empty leaves Google Drive off.
`google_drive_redirect_uri` (empty by default) puts `GOOGLE_DRIVE_REDIRECT_URI` in the api task when set; set it to
`postmessage` only if the first connection answers `redirect_uri_mismatch`.
The console steps: "Google Drive: set up the Picker" in `docs/OPERATIONS.md`.

## Billing

Follow "Set up Stripe and PayPal" in `docs/DEPLOY.md`, then put the keys in Secrets Manager before
turning a processor on, because a task cannot start while a secret it reads is empty:
`aws secretsmanager put-secret-value --secret-id bodha/staging/<name> --secret-string file://<file>`
for `stripe-secret-key`, `stripe-webhook-secret` and `paypal-client-secret`. Then set `billing` in
`production.auto.tfvars`: `stripe = true` (required; it hands the tasks the two Stripe secrets),
optionally `stripe_portal_configuration`, and for PayPal `paypal_client_id`, `paypal_webhook_id` and
`paypal_environment`; apply and re-run `deploy.yml` for the current SHA. Billing is per chart, so no price or plan id is
set here ([0074](../../docs/decisions/0074-per-chart-billing.md),
[0076](../../docs/decisions/0076-paypal-charged-monthly-from-a-saved-account.md)).

## Texts

Texts stay off until a registered toll-free number exists: request one in AWS End User Messaging
SMS (us-east-1), complete its toll-free verification, then set `sms_origination_number` (E.164,
for example `+18885550100`) and apply. That switches `SMS_TRANSPORT` to `sns`, passes the number and
grants `sns:Publish`; the app then offers texts again.

## HQ host

Set `admin_subdomain` (for example `admin`) and apply: a certificate for both hosts is created and
`tofu output dns_records` adds its validation CNAME and the `admin` CNAME to CloudFront. When that
certificate is `ISSUED`, set `admin_live = true` and apply; CloudFront then answers for both hosts
with it, `ADMIN_URL` reaches the api, worker and web task definitions, and the next release puts it in effect
(re-run `deploy.yml` for the current SHA to have it at once). Register `https://admin.<domain>/api/auth/<provider>/callback` with each sign-in
provider, then invite owners with a one-off task running
`python -m app.scripts.invite_hq "Full Name <email>" ...` on the worker task definition, whose role may send email (the migrate and bootstrap roles may not). A re-run of `deploy.yml` for a commit whose images exist skips the builds and only releases.

## Runtime database role

The api, worker, reader and bootstrap tasks always connect as `bodha_runtime`, a role without DELETE on retained
tables, no TRUNCATE and no schema rights; migrations connect as the master `bodha_app` through
`MIGRATION_DATABASE_URL`, and no setting points the app back at the master user. The migration that creates the role
reads `RUNTIME_DATABASE_PASSWORD`, which only the migrate task receives. The migrate and bootstrap tasks get only the
database URLs, `SECRET_KEY` and, for bootstrap, the first HQ account; no model or billing secret. Rotate by raising
`runtime_password_version` (default 1) in `production.auto.tfvars`, applying, running
`python -m app.scripts.runtime_password` once on the migrate task definition (it alters the role to the new
password), then forcing a new deployment of `api`, `worker` and `reader`: the secrets keep their ARNs, so a restart
reads the new values.

## Security headers

Both CloudFront behaviours carry the `bodha-staging-security` response headers policy, which sends
`Strict-Transport-Security: max-age=31536000; includeSubDomains` on every response, `/api/*` included (`preload` stays
off until the owner submits the domain to the browsers' preload list). Apply `bootstrap` before the first apply that
creates it: the operator's `bodha-staging-edge` policy gains create, read, update and list on response headers
policies, and no delete, because those policies cannot be scoped to Bodha's own; removing this one needs that
permission added for the change.

## HTTPS to the load balancer

`bodhaai.co` is served by GoDaddy's DNS, not Route 53, so the stack can neither validate a certificate for a new
name nor point a private name at the internal load balancer without a record added by hand. The design needs
neither: the load balancer's HTTPS listener uses the certificate CloudFront already serves (`www` and, once
`admin_live`, `admin`), and every CloudFront path forwards the viewer's `Host` header, which CloudFront checks the
origin's certificate against. The web server reaches the API at the public `https://www.<domain>` through CloudFront
instead of the load balancer's own name, which no public certificate can cover. Both cost nothing; the other working
option, a Route 53 private hosted zone for `www.<domain>` pointing at the load balancer inside the VPC, costs
$0.50 a month and route53 permissions the operator does not hold.

`edge_https` has no default: set it in `production.auto.tfvars`.

1. With `edge_https = false` and the domain live, apply: the HTTPS listener and its `/api/*` rule, a second VPC
   origin `bodha-staging-https` (HTTPS only) and the port 443 ingress from CloudFront are created; traffic still
   uses port 80. Wait until `aws cloudfront get-vpc-origin --id <id>` reports `Deployed`.
2. Set `edge_https = true` and apply alone: the distribution switches to the HTTPS origin (about five minutes) and
   the web task definition's `BACKEND_URL` becomes `https://www.<domain>`; re-run `deploy.yml` for the current SHA so
   web runs it. Check `https://www.<domain>/api/health/ready`, the admin host and the next canary.
3. To undo, set `edge_https = false`, apply and re-run the deploy: the port 80 listener and origin stay in place
   for this until a later change removes them, once HTTPS has run clean for a week.

## PHI isolation

The account also holds another product, so the keys, the documents bucket and the secrets refuse their data
actions to the account's other principals once `phi_isolation = true` (no default: set it in
`production.auto.tfvars`). The allow-list (`modules/data/isolation.tf`) is every Bodha role (`execution`, `app`,
`plain`, `backup`, `deploy`, `ses-intake`, `ses-receipt`, `break-glass`), service-linked roles, the principal that
runs tofu and any ARN in `operator_arns`. A deny never names a policy action (`kms:PutKeyPolicy`,
`s3:PutBucketPolicy`, `s3:DeleteBucketPolicy`, `secretsmanager:PutResourcePolicy`, `secretsmanager:DeleteResourcePolicy`),
so the operator can always undo it. The inbound mail objects are encrypted with the data key, so the key's deny
covers them too.

1. Before: list who used the data key in the last 90 days; every name must be a Bodha role, the operator, an
   `aws-service-role` or an AWS service:
   `aws cloudtrail lookup-events --lookup-attributes AttributeKey=ResourceName,AttributeValue=<data key ARN> --max-results 50 --output json | jq -r '.Events[].CloudTrailEvent | fromjson | .userIdentity | (.arn // .invokedBy // .type)' | sort -u`.
   Save the current policies: `aws kms get-key-policy --key-id alias/bodha-staging --policy-name default --output text > data-key.json`,
   the same for `alias/bodha-staging-signing` into `signing-key.json`, and
   `aws s3api get-bucket-policy --bucket <documents bucket> --query Policy --output text > documents.json`.
2. Set `phi_isolation = true` and apply alone. Check readiness (`/api/health/ready`), one upload and its read, the
   worker's log, `aws secretsmanager describe-secret --secret-id bodha/staging/secret-key` and one
   `get-secret-value` as the operator.
3. To undo, set `phi_isolation = false` and `tofu apply -refresh=false`. If tofu itself is refused, from the CLI:
   `aws kms put-key-policy --key-id alias/bodha-staging --policy-name default --policy file://data-key.json` (and the
   signing key), `aws s3api put-bucket-policy --bucket <documents bucket> --policy file://documents.json`, and
   `aws secretsmanager delete-resource-policy --secret-id <name>` for each secret.

The operator's `bodha-staging-edge` policy (`bootstrap`) lets it update or delete CloudFront distributions and VPC
origins, SES identities and configuration sets, ACM certificates and AWS Backup vaults, locks and plans only when
they carry `Project = bodha-coder`, which the production stack's default tags put on all of them. Before applying
`bootstrap`, confirm the tag on each with `aws cloudfront list-tags-for-resource`, `aws sesv2 list-tags-for-resource`,
`aws acm list-tags-for-certificate` and `aws backup list-tags`. Creating, tagging and reading stay on `*` because
a new resource has no tags yet when it is created. To undo, apply `bootstrap` from the previous commit.

## Break-glass access

`modules/app/break_glass.tf` defines the `bodha-staging-break-glass` task (psql, signing in as `bodha_breakglass`
with `verify-full` against `modules/app/rds-ca-us-east-1.pem`, the region's RDS certificates) and its role, and the
cluster logs every ECS Exec session to `/bodha-staging/break-glass`. The database parameter group loads pgaudit and
logs connections at the next reboot, and the database log is exported to CloudWatch; the reboot and the one-time
SQL that creates `bodha_breakglass` are in `docs/OPERATIONS.md` (Break-glass SQL, once). The data key's policy lets
CloudWatch Logs encrypt those two groups.

## Database certificate check

`database_tls_verify` has no default: set it in `production.auto.tfvars`. `true` puts
`DATABASE_CA_FILE=/app/rds-global-bundle.pem` on the api, worker, reader, migrate and bootstrap task definitions, and
the app then checks the database's certificate and name against the RDS bundle in the image. Turn it on only after a
release has put an image with the bundle on every service: set `true`, apply, then re-run `deploy.yml` for the
current SHA, which copies the new task definitions. To undo, set `false`, apply and re-run the deploy.

## Reader

The `reader` service runs beside the worker: the worker's image, command, network, roles and secrets with
`WORKER_ROLE=reader`, reading 16 notes at once and running no scheduled job
([0111](../../docs/decisions/0111-parallel-reading.md)). It scales between 0 and `reader_max` tasks (default 1): a
reader starts when notes have waited two minutes and stops after 15 minutes with nothing queued or being read
(`modules/app/scaling.tf`, [0133](../../docs/decisions/0133-ten-thousand-notes-and-idle-cost.md)). OpenTofu ignores
the reader's task count, which the scaling owns; the `moved` block in `modules/app/services.tf` keeps the existing
service when it leaves the `for_each`. The reader runs on Fargate Spot unless `spot_reading = false`; the worker always runs on on-demand Fargate.

`database_max_connections` (default 80) is the database's `SHOW max_connections`; it must be at least 75 and puts
the connection alarm at 80% of it. `reader_max` refuses more readers than it holds: two api tasks during a release
(30), the worker (23), 16 a reader, one break-glass session and the 5 RDS reserves, so 79 or 80 allows one reader.
`reader_max = 0` means no reader: the scaling target stays, with a maximum of 0, so Application Auto Scaling stops a
reader that is running, and the two policies and alarms are removed (the `moved` block in `modules/app/scaling.tf`
keeps the target that existed while it had a `count`). On a new stack, keep `-var reader_max=0` until one release
has put a real image on the reader's task definition: the first one OpenTofu registers carries the `bootstrap`
placeholder tag.

## Retention

Everything is kept at least `retention_days` (2557, seven years; the variable refuses less):
document versions under S3 Object Lock in governance mode (old versions move to Glacier Instant
Retrieval after 90 days), monthly database snapshots in the `records` backup vault whose lock refuses
shorter retention, CloudWatch log groups, and a CloudTrail trail with log file validation and S3 data
events for the documents bucket, written to its own Object Lock bucket. Governance mode lets a role
with `s3:BypassGovernanceRetention` or `backup:DeleteBackupVaultLockConfiguration` act in a documented
emergency (misfiled PHI, a court order); the application roles have neither.

Rotate the master password by raising `database_password_version` and applying: RDS takes the new password and
`bodha/staging/database-url` gets it under the same ARN. Only the migrate task reads that secret, and each run
reads it afresh, so nothing needs restarting.

## Email intake

Practices email visit notes to their own address at a subdomain
([0046](../../docs/decisions/0046-email-intake.md), [DEPLOY-INTAKE.md](../../docs/DEPLOY-INTAKE.md#option-3-email-to-the-practices-own-address)).
The apex domain's mail records (Microsoft 365) are not touched.

1. Apply `bootstrap` once more: the operator's `bodha-staging-edge` policy gains the SES receipt-rule
   actions (on `*`, as SES offers no resource-level permissions for them) and the Lambda actions on
   `function:bodha-*`.
2. Set `email_intake_subdomain = "intake"` and apply. This builds the function `bodha-staging-ses-intake`
   from `infra/ses_intake/handler.py`, its log group (2557 days), its role, the SES receipt role, the rule
   set `bodha-staging-intake` with its one rule, and the permission for SES to invoke the function. The
   rule set is not active yet, and the app still answers that email intake is unavailable. If the first
   apply stops at the receipt rule with "Could not write to bucket", the new role had not propagated:
   apply again.
3. Add the record `tofu output dns_records` now lists at GoDaddy, in the `bodhaai.co` zone:
   type `MX`, host `intake`, points to `inbound-smtp.us-east-1.amazonaws.com`, priority `10`, TTL one
   hour. Leave every other record as it is. `nslookup -type=mx intake.bodhaai.co` should answer it.
4. Run `aws ses describe-active-receipt-rule-set --region us-east-1`. Only one receipt rule set can be
   active per account and region, and this account is shared: if it names a rule set other than
   `bodha-staging-intake`, stop and ask the owner, because activating ours would switch that one off.
5. With nothing else active, set `email_intake_live = true`, apply and re-run `deploy.yml` for the current SHA:
   the rule set becomes active and `EMAIL_INTAKE_DOMAIN=intake.bodhaai.co` reaches `api` and `worker`.
   An admin can then get an address and Send a test (Settings, Setup, Automatic intake).

To stop receiving, set `email_intake_live = false` and apply (the rule set is deactivated and the app
stops offering addresses; addresses and records stay), then remove the MX record.

## Error tracking

Set `sentry_dsn` (the Python project) and `web_sentry_dsn` (the Next.js project) and apply, after the
legal step in `docs/DEPLOY.md` (Error tracking). Each non-empty DSN is stored write-only as
`bodha/staging/sentry-dsn` or `bodha/staging/web-sentry-dsn` and read by the task definitions; empty
means no secret and no SDK. Re-run `deploy.yml` for the current SHA afterwards: a new secret is a change to
the task definitions, which only a release puts in effect.
