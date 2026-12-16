# 0147 Infrastructure fixes of 17 December

Date: 2026-12-17

## Context

The infrastructure audit of 17 December asked for these rules:

- only a deploy job on `main` may assume the deploy role;
- in an account shared with another product, only Bodha's roles may use Bodha's keys, documents and secrets;
- runbooks must roll out OpenTofu changes in a way that actually takes effect;
- browsers must be told to keep to HTTPS;
- a person's break-glass database session must leave a lasting record;
- traffic inside the VPC must be encrypted, and the database's certificate checked;
- least privilege must not depend on one line in a gitignored tfvars file.

The production stack is live, and the lead applies every change in stages, so each change that could stop the
service has its own switch and its own rollback.

## Decision

**Deploy trust.** The deploy role's trust keeps the audience and the `production` environment subject and adds
`token.actions.githubusercontent.com:ref = refs/heads/main`. The environment's branch rule (main only) is set in
GitHub.

**Least privilege.** The `runtime_database` toggle is removed: api, worker, reader and bootstrap always connect as
`bodha_runtime`. Migrate holds the owner URL, the runtime password and `SECRET_KEY`; bootstrap holds the runtime URL,
`SECRET_KEY` and its HQ account. Production declares `runtime_password_version`.

**Rollouts.** Services ignore their task definitions, so a task-definition change takes effect only when
`deploy.yml` runs again. Runbooks say so, and keep a forced new deployment for secret values changed under the same
ARN.

**HSTS.** A CloudFront response headers policy sends `Strict-Transport-Security: max-age=31536000;
includeSubDomains` on both cache behaviours, `/api/*` included, and the web server sends the same header. `preload`
waits for the owner. The operator may create, read, update and list response headers policies but not delete them,
because they cannot be scoped to Bodha's own.

**HTTPS inside the VPC.** `bodhaai.co` is on GoDaddy's DNS, so the stack cannot validate a new name or point a private
name at the internal load balancer without a hand-made record. The load balancer's new HTTPS listener (TLS 1.3
policy) reuses the certificate CloudFront serves. Every CloudFront path forwards the viewer's `Host` header, which
CloudFront checks the origin certificate against. A VPC origin cannot be changed while in use, so a second, HTTPS-only
VPC origin is created beside the first. The web server reaches the API at the public `https://www.bodhaai.co`
through CloudFront. Both cost nothing. A Route 53 private hosted zone would keep that call inside the VPC for $0.50 a
month and new operator permissions.

**Database certificate.** The API image carries the RDS global bundle, pinned by SHA-256 and readable by the app user.
`DATABASE_CA_FILE` makes the engine, the migrations and the runtime password script verify the certificate and host
name. The `ssl=require` URLs stay as they are, so no secret changes.

**Break-glass record.** OpenTofu defines the break-glass task: psql as `bodha_breakglass`, `verify-full` against the
region's RDS certificates passed in its environment. Its role may only open exec channels and write its log. The
cluster logs exec sessions in full to `/bodha-staging/break-glass`, which is treated as PHI. The database logs
connections and disconnections and preloads pgaudit. `bodha_breakglass`, a member of `bodha_runtime`, is set to
`pgaudit.log = 'all'` by one-time SQL in OPERATIONS. The `postgresql` log is exported. Both groups use the data key
and are kept 2557 days. The data key's policy lets CloudWatch Logs use it for Bodha's log groups only.

**PHI isolation.** The data and signing keys, the documents bucket and every generated secret deny their data actions
to principals of this account outside an allow-list. The allow-list is every Bodha role, service-linked roles,
whoever runs OpenTofu and `operator_arns`. AWS services acting themselves are exempt. No policy action is ever
denied, so the operator can always undo it. The operator may update or delete CloudFront, SES, ACM and Backup
resources only when they carry `Project = bodha-coder`. Create, tag and read stay on `*`, because a resource has no
tags while it is being created.

**Staged switches.** `database_tls_verify`, `edge_https` and `phi_isolation` have no default, so a missing line
stops the plan instead of silently choosing. pgaudit takes effect at a reboot the lead schedules.

**Request size at the edge.** CloudFront accepts request bodies up to 64 GB, and its functions cannot read a
body. The load balancer sets no body limit. AWS WAF reads only the first 64 KB of a body, so it could refuse large
uploads only by their `Content-Length`, which a chunked upload leaves out, and it is billed monthly. No edge limit is
added. The API's own request-size limit is the one that holds.

## Consequences

- The load balancer still reaches the tasks over HTTP inside the private subnets.
- The port 80 listener, the first VPC origin and their ingress stay for a quick switch back. A later change removes
  them once HTTPS has run clean for a week.
- The schema owner's sessions are not under pgaudit, since migrations use that role too. In a break-glass session
  they are still recorded by the exec session log and the connection log.
- The canary should get a GitHub environment of its own, and `deploy.yml` should refuse a dispatch from another
  branch. Both are outside the infrastructure files.
