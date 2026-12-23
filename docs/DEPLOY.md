# Deploy

How Bodha Assure is packaged, run locally with Docker Compose, and deployed on AWS. Day-two
procedures are in [OPERATIONS.md](OPERATIONS.md); the load test is in
[tools/load/README.md](../tools/load/README.md). Decision: [0016](decisions/0016-containers-and-deployment.md).

## Images

| Image | Built from | Base | Runs as | Starts |
|---|---|---|---|---|
| `bodha-coder-api` | `backend/Dockerfile` | `python:3.14.10-slim-trixie` (pulled from `public.ecr.aws/docker/library`, the same digests as Docker Hub without its pull limits) | uid 10001 | `api` (default), `worker`, `migrate`, or any command |
| `bodha-coder-web` | `frontend/Dockerfile` | `node:24.22.3-trixie-slim` (from `public.ecr.aws/docker/library`) | uid 1000 | `node server.js` (Next standalone) |

The API image installs the dependencies pinned in `backend/pyproject.toml` from wheels only (the
build fails rather than compile), then the app itself, in a build stage; the final stage holds the
virtual environment, `alembic.ini`, `alembic/`, `docker-entrypoint.sh` and the RDS certificate authority bundle
`/app/rds-global-bundle.pem`, and no compiler or source tree. The bundle is fetched at build from
`https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem` and checked against the SHA-256 pinned in
`backend/Dockerfile`; when AWS publishes a new bundle the build fails until that checksum is updated from a fresh
download. One image serves three roles:

| Command | Runs |
|---|---|
| `api` | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips $FORWARDED_ALLOW_IPS --workers $WEB_CONCURRENCY --timeout-keep-alive 65 --timeout-graceful-shutdown 25 --limit-concurrency 512 --no-access-log` |
| `worker` | `python -m app.worker` |
| `migrate` | `alembic upgrade head` |
| anything else | that command, for example `python -m app.scripts.bootstrap_hq` |

`FORWARDED_ALLOW_IPS` defaults to `127.0.0.1` and `WEB_CONCURRENCY` to `1`. Set
`FORWARDED_ALLOW_IPS` to the addresses of the proxies in front of the API (on AWS, the VPC CIDR) so
rate limits and the access log see the visitor's address. The app reads the same setting to decide
whether to believe `X-Forwarded-Host`, which the web server's `/api` rewrite sends with the browser's
host ([0033](decisions/0033-hq-on-its-own-host.md)). When `GOOGLE_CREDENTIALS_JSON` holds a
Google credential (a service account key or a workload identity federation configuration), the
entrypoint writes it to a private temporary file, points `GOOGLE_APPLICATION_CREDENTIALS` at it and
removes the variable, so Vertex AI credentials can come from Secrets Manager. The image's
`HEALTHCHECK` calls `/api/health`; turn it off for `worker` and `migrate` containers.

The web image is built once and pointed at an API at start: `BACKEND_URL` (required, for example
`http://api:8000`) is written into the standalone server's rewrite table before `node server.js`
starts. Next.js fixes rewrites at build time, so the build uses the placeholder
`http://backend-url.invalid`, records every file that contains it, and fails if
`.next/routes-manifest.json` is not one of them. Only those files and `.next/cache` are writable by
the runtime user. The server also reads `BACKEND_URL` at request time to render `/` and `/pricing` with the plan
catalog (kept an hour in `.next/cache`); nothing is fetched at build.

Neither image contains a secret or an `.env` file; both `.dockerignore` files keep them out of the
build context. Tag images with the git commit SHA, push to ECR with immutable tags and scan on
push (OpenTofu's repositories are `bodha-staging-api` and `bodha-staging-web`, keeping the last 20
images). CI builds both images on every push (`images` job) without pushing, and the `e2e` job runs the
browser journeys against a production build of the web app with the API and worker beside it
([0050](decisions/0050-browser-journeys-and-production-canary.md)). Every Python dependency
has arm64 wheels, so `docker buildx build --platform linux/arm64` produces Graviton images when
wanted; CI builds amd64.

## Health and logs

| Endpoint | Answers |
|---|---|
| `GET /api/health` | liveness: `200 {"status": "ok"}` while the process serves requests |
| `GET /api/health/ready` | readiness: `SELECT 1` on the database and `HeadBucket` on the object store, two seconds each; `200` with `{"status": "ready", "checks": {...}}`, or `503` naming the failed check as `unavailable` |

Load balancer and container health checks use liveness. Readiness is for the release smoke check
and synthetic monitoring; never let it restart tasks, or a storage outage restarts every task. The
nightly production canary (`.github/workflows/canary.yml`) checks readiness on both hosts and signs in
read-only as two canary accounts; its accounts and secrets are in
[OPERATIONS.md](OPERATIONS.md#production-canary).

Every process writes one JSON object per line to standard output through
`app/core/logging.py`: `time`, `level`, `logger`, `message`, `request_id` inside a request, and
the event's own fields. The API writes one `bodha.access` line per request with `method`, `route`
(the route template, such as `/api/notes/{note_id}`, or `unmatched`), `status`, `duration_ms` and
`request_id`; uvicorn's own access log is off. A request's `X-Request-ID` is kept when it is 16 to
64 hexadecimal characters or dashes, otherwise a new one is issued, and the response always
carries it.

The access line never carries query strings, raw paths, bodies, headers or client addresses, and
log messages name records by id only, never by email, name or token. Exceptions are logged by
type, the last 20 stack frames and the types of their causes;
their messages are not logged, because messages from the app and its libraries can carry file
names (which include patient names) or SQL parameters.

The worker writes a CloudWatch Embedded Metric Format line once a minute: namespace `BodhaCoder`,
metrics `QueuedAnalyses` (queued and due) and `RunningAnalyses`, no dimensions. CloudWatch Logs
turns these lines into metrics without an agent. Every worker task reports the same counts, so
alarms and scaling use the `Maximum` statistic.

## Local and staging with Docker Compose

`docker-compose.yml` runs Postgres 17, LocalStack (S3, SES and SNS), a one-shot `migrate`, `api`,
`worker` and `web`. Only `web` (`127.0.0.1:3000`) and LocalStack (`127.0.0.1:4566`) are published,
on the loopback address.

1. `copy .env.compose.example .env.compose` and fill in every key. `.env.compose` is ignored by git.

   | Key | Value |
   |---|---|
   | `POSTGRES_PASSWORD` | letters and digits only (it is placed in a URL) |
   | `SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `MFA_ENCRYPTION_KEY` | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
   | `CLEARINGHOUSE_ENCRYPTION_KEY` | another key made the same way; empty keeps SFTP connections unavailable (portal downloads still work) |
   | `EHR_KEY_ENCRYPTION_KEY` | optional; the same command, a different key. Empty keeps the EHR connection unavailable |
   | `GEMINI_API_KEY` | a key for test data only |
   | `LOCALSTACK_AUTH_TOKEN` | from a free LocalStack account; LocalStack requires one since its 2026.03 release |
   | `APP_URL`, `COOKIE_SECURE` | leave empty for `http://localhost:3000` and `true` |
   | `ADMIN_URL` | empty keeps HQ on `APP_URL`; `http://admin.localhost:3000` puts HQ on its own host (browsers send `*.localhost` to this machine) |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | empty unless testing Google sign-in |
   | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT` | empty unless testing Microsoft sign-in; the tenant defaults to `common` |
   | `YAHOO_CLIENT_ID`, `YAHOO_CLIENT_SECRET` | empty unless testing Yahoo sign-in |
   | `BOOTSTRAP_HQ_EMAIL`, `BOOTSTRAP_HQ_PASSWORD` | the first HQ account |

2. `docker compose --env-file .env.compose up --build`
3. `docker compose --env-file .env.compose run --rm migrate python -m app.scripts.bootstrap_hq`
4. Open `http://localhost:3000` (HQ at `http://admin.localhost:3000` when `ADMIN_URL` is set).

LocalStack's ready hook (`tools/localstack/init_aws.py`) creates the bucket (versioned, encrypted,
public access blocked) and the SES identity for `MAIL_FROM`; LocalStack reports healthy only after
the hook succeeds. The backend reaches LocalStack through `S3_ENDPOINT_URL` and `AWS_ENDPOINT_URL`
(boto3 sends SES and SNS calls there), both `http://localhost.localstack.cloud:4566`; inside the
network that name is an alias of the LocalStack container, and on the host it resolves to
`127.0.0.1`, so signed PDF links open in the browser. Sent emails are at
`http://localhost:4566/_aws/ses` and texts at `http://localhost:4566/_aws/sns/sms-messages`.

Compose and CI run the API, the worker and the migrations as the one database user (`bodha`), with
no `RUNTIME_DATABASE_PASSWORD`, so no `bodha_runtime` role is created there. The immutability triggers
still refuse changes from that user unless a transaction sets `bodha.maintenance`, which the tests do
only to build old rows.

The compose stack is for test data only. LocalStack is not covered by any business associate
agreement, so real patient documents never go into it. For a shared staging host, put a TLS proxy
in front of `127.0.0.1:3000` and set `APP_URL` to its `https://` address.

## Continuous integration

Every test, type check and build runs on GitHub Actions, never on a development machine. The public
repository runs the checks; the private origin releases.

| Workflow | Repository | When | Does |
|---|---|---|---|
| `ci.yml` | `ankits1802/bodha-coder` | push to `main`, pull requests | the seven jobs below |
| `codeql.yml` | `ankits1802/bodha-coder` | push to `main`, Mondays 04:17 UTC, by hand | CodeQL `security-extended` for Python, JavaScript and TypeScript, and the workflows |
| `deploy.yml` | `CHARTMATE-APP/bodha-coder` | push to `main`, by hand on `main` | [Releases](#releases-migrations-first) |
| `canary.yml` | `CHARTMATE-APP/bodha-coder` | 08:17 UTC nightly once `CANARY_ENABLED` is `true`, by hand on `main` | the read-only production walk ([OPERATIONS.md](OPERATIONS.md#production-canary)) |

```mermaid
flowchart LR
    push["Push or pull request, ankits1802/bodha-coder"] --> hygiene["hygiene: ruff on tools and infra, tools/hygiene_check.py"]
    push --> backend["backend on Postgres 17: requirements.lock matches pyproject.toml, ruff, openapi.json unchanged, alembic up and down, pytest"]
    push --> frontend["frontend: schema.ts unchanged, lint, typecheck, unit tests, next build"]
    push --> e2e["e2e: Postgres, moto, the API and worker on the demo model, next build and next start"]
    push --> load["load: Postgres, moto, the API, a worker and a reader on the demo model; 10,000 notes uploaded, read and timed"]
    push --> images["images: both images build, imports, user ids, web smoke on a placeholder BACKEND_URL, compose config, k6 inspect"]
    push --> infra["infra: tofu fmt and validate for both stacks, bash -n release.sh"]
    e2e --> journeys["chromium: frontend/e2e/journeys, one day per role, axe on every page"]
    e2e --> world["sweep-setup: seeds the shared sweep world"]
    world --> light["sweep: light, default text"]
    world --> dark["sweep-dark: the browser's dark scheme"]
    world --> larger["sweep-larger: Larger text"]
```

The journeys, the sweep and the canary rehearsal are described in
[ARCHITECTURE.md](ARCHITECTURE.md#browser-journeys-and-the-production-canary); a failed `e2e` run keeps
traces, screenshots and the server logs for seven days. The `load` job, its thresholds and its artifacts are
described in [tools/load/README.md](../tools/load/README.md).

The workflows' token may only read the repository, except where a workflow asks for more (`codeql.yml` writes
its findings, `deploy.yml` asks for an OIDC token). No checkout keeps the token in `.git/config`, and every job
stops at a time limit: `hygiene` 10 minutes, `backend` 90, `frontend` 30, `e2e` 45, `load` 180, `images` 30,
`infra` 15, CodeQL 60, the deploy 90 and the canary 15. Each action runs at the commit of its latest release,
the same commit in every workflow; the versions are listed in [0146](decisions/0146-releases-gated-on-ci-and-checked-after-rollout.md). A newer run of a pull request
cancels its older one, but runs for pushes to `main` are grouped by commit, so every commit on `main` gets a
complete run. The release reads those runs (Releases, below).

## AWS reference deployment

Production is provisioned from `infra/tofu` with OpenTofu and released by `deploy.yml` from the
CHARTMATE-APP repository ([0025](decisions/0025-staging-on-aws.md), runbook in
[infra/tofu/README.md](../infra/tofu/README.md)). The running system and its connections are drawn in
[ARCHITECTURE.md](ARCHITECTURE.md#system-context). The sections after the next one describe the
reference design that deployment grows into.

### What OpenTofu builds today

One stack, `infra/tofu/envs/production`, is production (`APP_ENVIRONMENT=production`). AWS names keep the
`bodha-staging` prefix and secrets stay under `bodha/staging/`, because renaming would rebuild the
database, load balancer, repositories and secrets ([0025](decisions/0025-staging-on-aws.md)).

| Part | Built today | Reference, below |
|---|---|---|
| Front door | CloudFront for `www.bodhaai.co` and `admin.bodhaai.co` (one ACM certificate, TLS 1.2 or later, HTTP/2 and 3), reaching an internal load balancer through a VPC origin, on port 80 until `edge_https = true` and then over HTTPS on port 443 with the same certificate, which matches the viewer's `Host` header forwarded on every path ([infra/tofu/README.md](../infra/tofu/README.md#https-to-the-load-balancer)); `/_next/static/*` cached, every other path uncached; `/api/*` to `api`, the rest to `web`; a response headers policy adds `Strict-Transport-Security: max-age=31536000; includeSubDomains` to every response, `/api/*` included (the web server sends the same header itself) | public load balancer with HTTPS and AWS WAF |
| Network | two zones; tasks in public subnets with public IPs, inbound only from the load balancer; load balancer and database in private subnets; an S3 gateway endpoint; no NAT gateway, so outbound addresses change with each task | three zones, tasks in private subnets behind a NAT gateway per zone, interface endpoints |
| Compute | cluster `bodha-staging`, services `api`, `worker`, `reader`, `web`; `api`, `web` and `worker` one task each on on-demand Fargate (`desired_counts`), `reader` 0 to `reader_max` (1) tasks on Fargate Spot, following the queue (`spot_reading = false` puts the reader on on-demand); `api` 0.25 vCPU and 1 GB, `web` 0.25 vCPU and 512 MB, `worker` and `reader` 0.5 vCPU and 2 GB with `AI_WORKERS=16` each; `reader` is the worker image and command with `WORKER_ROLE=reader`, reading only ([0111](decisions/0111-parallel-reading.md)); `worker` and `reader` deploy stop-first, `api` and `web` start the new task first; `web` reaches the API through the load balancer over HTTP until `edge_https = true`, then at the public `https://www.bodhaai.co` through CloudFront (`BACKEND_URL`); Container Insights off; only the reader scales (Reader autoscaling, below) | the sizes and autoscaling below, Service Connect |
| Database | RDS PostgreSQL 17 `db.t4g.micro`, single zone, gp3 20 GB growing to 200 GB, backups kept 35 days, TLS forced, query values kept out of the logs, deletion protection | Multi-AZ `db.m7g.large` |
| Database roles | `bodha_app` is the master user, owns the schema and migrates; `api`, `worker`, `reader` and `bootstrap` always connect as `bodha_runtime` ([infra/tofu/README.md](../infra/tofu/README.md#runtime-database-role)) | a separate master user; `bodha_runtime` always |
| Task roles | `api` and `worker` share one role: the documents bucket, the inbound mail objects, the data key, the signing key, SES sending, `textract:DetectDocumentText` for scanned pages ([0096](decisions/0096-highlights-on-scanned-pdfs.md)) and, once texts are on, `sns:Publish`; `migrate`, `bootstrap` and `web` run with a role that may do nothing | one role per service, below |
| PHI isolation | while `phi_isolation = true`, the data and signing keys, the documents bucket and every generated secret refuse their data actions (decrypt, encrypt, generate data keys, grants, sign; get, put and delete objects; read or change a secret value) to any principal of this account that is not a Bodha role, the operator or a service-linked role; AWS services acting themselves are not affected, and no policy-changing action is ever refused ([infra/tofu/README.md](../infra/tofu/README.md#phi-isolation)). The operator's edge policy may update or delete CloudFront, SES, ACM and AWS Backup resources only when they carry `Project = bodha-coder` | the same, in an account of its own |
| Model | the Gemini Developer API (`GEMINI_BACKEND=developer`, secret `gemini-api-key`); the `gemini_backend` variable accepts only `developer` until Vertex AI credentials are wired | Vertex AI (Agreements, below) |
| Records | documents bucket `bodha-staging-documents-<account>` with versioning and Object Lock (governance, 2557 days); monthly database snapshots in the `bodha-staging-records` vault, locked to 2557 days; a CloudTrail trail with S3 data events into its own Object Lock bucket; log groups kept 2557 days | the same, plus a copy in a separate backup account |
| Email | SES domain identity `bodhaai.co` (Easy DKIM, MAIL FROM `mail.bodhaai.co`), sender `no-reply@bodhaai.co`; email intake on `intake.bodhaai.co` ([infra/tofu/README.md](../infra/tofu/README.md#email-intake)) | the same |
| Texts | off (`SMS_TRANSPORT=outbox`) until `sms_origination_number` is set | SNS with a registered number |
| Watching | a Route 53 HTTPS health check of `/api/health/ready` from three regions; alarms to one SNS topic that emails `alert_email`: API 5xx above 10 in five minutes, unhealthy targets per target group, worker metrics missing, queue stuck (queued with nothing running), database CPU above 80%, connections above 80% of `database_max_connections` and free storage under 4 GiB, site down; a CloudWatch dashboard; a monthly budget with alerts at 80% and 100% | the alarm table below |
| Releases | `deploy.yml` on every push to `main` of CHARTMATE-APP once every CI job passed on the same commit in the public repository, through the `bodha-staging-deploy` role (GitHub OIDC, trusted only for the `production` environment on `refs/heads/main`) | Releases, below |

### Agreements

- **AWS**: accept the AWS Business Associate Addendum in AWS Artifact for every account that
  stores or processes PHI, and use only HIPAA eligible services. Everything below (VPC, ELB, ECS on
  Fargate, ECR, RDS, S3, KMS, Secrets Manager, CloudWatch, CloudTrail, SES, SNS and AWS End User
  Messaging SMS, AWS Backup, WAF) is on the list today; check the current list before go-live.
- **Google**: sign the Google Cloud BAA for the production project and run the worker with
  `GEMINI_BACKEND=vertex` ([0012](decisions/0012-vertex-ai.md)): Gemini on Vertex AI is a covered
  service, the Gemini Developer API (`GEMINI_API_KEY`) is not, so it is for test data only. Use a
  regional US `GOOGLE_CLOUD_LOCATION`, keep the project to covered services, turn off Vertex AI data
  caching and request the abuse-monitoring logging exemption for zero data retention. The worker's
  Google identity is a service account with `roles/aiplatform.user` on that project only.
- **Twilio**, if used instead of SNS, needs its own BAA review; messages carry links and codes,
  never patient details.
- Keep production and staging in separate AWS accounts and Google projects. Staging holds synthetic
  data only.

### Network

- One VPC across three Availability Zones: public subnets for the ALB and a NAT gateway per zone,
  private subnets for the tasks, isolated subnets for RDS.
- Security groups: ALB accepts 443 (and 80, redirected) from the internet; `web` accepts 3000 from
  the ALB; `api` accepts 8000 from the ALB and from `web`; RDS accepts 5432 from `api` and
  `worker` (the `migrate` task uses the worker's group).
- VPC endpoints keep AWS traffic private: S3 (gateway), and interface endpoints for ECR (api and
  dkr), CloudWatch Logs, Secrets Manager, KMS, STS, SES (`email`) and SNS. Vertex AI, Google
  sign-in and Twilio leave through the NAT gateway, and so does SFTP to the clearinghouses practices
  connect (`api` for Read host key, Test connection and Send claims; `worker` for the response
  folders). The tasks' outbound rule already allows it; the application itself refuses any host that
  resolves to a private, loopback or link-local address, so a practice cannot reach the VPC
  ([0051](decisions/0051-clearinghouse-837p.md)). A clearinghouse that allows SFTP only from listed
  addresses needs the NAT gateways' Elastic IPs.
- Requests to practices' EHRs leave the same way (`api` for Save and Test connection, `worker` for the
  pulls) and go only to public https addresses ([0060](decisions/0060-ehr-connection-over-fhir.md)); an
  EHR that allows only listed addresses needs the same Elastic IPs. The OpenTofu deployment still runs
  tasks in public subnets with addresses that change with each task, so neither allow-list works there
  until it has NAT gateways.

### Load balancer

- HTTPS listener with an ACM certificate and `ELBSecurityPolicy-TLS13-1-2-2021-06`; the HTTP
  listener only redirects to HTTPS. Set the listener's `Strict-Transport-Security` response header.
- Rules: `/api/*` to the `api` target group (health check `/api/health`), everything else to the
  `web` target group (health check `/sign-in`). The API is reached directly, so uploads do not pass
  through the Next.js proxy and its timeout.
- Idle timeout 120 seconds (large uploads), drop invalid header fields, desync mitigation
  `strictest`, deletion protection on.
- AWS WAF with the managed common, known-bad-inputs and IP reputation rule groups, and a
  rate-based rule on `/api/auth/*` in front of the app's own limits.
- ALB access logs record full request URLs, so they stay off unless they go to a bucket handled as
  PHI (SSE-KMS, restricted, same lifecycle as the documents). Since 17 December 2026 no address
  carries what people type to find a patient: the queue search, the search palette, HQ search and the
  access log's patient name and birth date go in POST bodies, the GETs refuse them, and the sign-in
  page's `next` drops them ([0144](decisions/0144-frontend-data-layer-review-queue-session-and-search-fixes.md)).
  Neither the load balancer nor CloudFront has written access logs, and the API's own request log
  records only the route template, so no earlier log holds such text.

### ECS on Fargate

One cluster with Container Insights on (scaling uses its `RunningTaskCount`).

| Service | Command | Size | Tasks | Notes |
|---|---|---|---|---|
| `api` | `api` | 1 vCPU, 2 GB | 2 to 6, two zones | target group port 8000; `WEB_CONCURRENCY=1`; scale on CPU 60% |
| `worker` | `worker` | 1 vCPU, 2 GB | 1 | no load balancer; container health check off; reads and runs every scheduled job; stop-first deploys |
| `reader` | `worker`, `WORKER_ROLE=reader` | 1 vCPU, 2 GB | 1 to 4 | no load balancer; container health check off; reads only; scales on the queue (below); stop-first deploys |
| `web` | default | 0.5 vCPU, 1 GB | 2 to 4, two zones | target group port 3000; `BACKEND_URL=http://api:8000` |

- Service Connect publishes `api` as `api:8000` inside the namespace, which is what `web` uses.
- Task definitions: `awslogs` driver to one log group per service, `initProcessEnabled: true`,
  `stopTimeout` 30 seconds for `api` and `web` and 120 for `worker` and `reader`. `api`, `worker` and `reader` run with
  `readonlyRootFilesystem: true` and an ephemeral volume at `/tmp` (uploads are spooled there);
  `web` rewrites its route table at start and so keeps a writable root.
- Deployments: rolling with minimum healthy 100% and maximum 200% for `api` and `web`; `worker` and
  `reader` stop the old task before starting the new one (minimum 0%, maximum 100%), which bounds the database
  connections during a release; the deployment circuit breaker with rollback on all four.
- ECS Exec stays off for `api`, `worker` and `reader` in production. The `bodha-staging-break-glass` task
  definition (OpenTofu, `modules/app/break_glass.tf`) is the only one run with it, under its own role that may only
  open exec channels and write its session log. The cluster logs every exec session in full (`OVERRIDE`) to
  `/bodha-staging/break-glass`, encrypted with the data key and kept 2557 days; the output holds PHI, so that group is
  treated as PHI. The deploy role can neither run that family nor pass its role.
- The execution role pulls from ECR, writes the log groups, and reads exactly the secrets its task
  definition references (with `kms:Decrypt` on the secrets key).

| Task role | Allows |
|---|---|
| `api` | `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:ListBucket` on the documents bucket; `kms:GenerateDataKey`, `kms:Decrypt` on its key; `kms:Sign`, `kms:Verify`, `kms:GetPublicKey` on the signing key; `ses:SendEmail` on the sending identity and configuration set; `sns:Publish` |
| `worker` | the same S3 and KMS actions, `ses:SendEmail`, `sns:Publish`, `textract:DetectDocumentText` (on `*`; the action takes no resource) |
| `migrate` | nothing beyond the database |
| `web` | nothing |
| `break-glass` | the four `ssmmessages` channel actions ECS Exec needs, and writing its own session log group |

### Configuration

The `reader` task takes the worker's settings and secrets, with `WORKER_ROLE=reader`.

| Setting | `api` | `worker` | `migrate` | Source |
|---|---|---|---|---|
| `DATABASE_URL` (`postgresql+asyncpg://bodha_runtime:…@<endpoint>:5432/bodha?ssl=require`, the runtime role) | yes | yes | | secret |
| `MIGRATION_DATABASE_URL` (`postgresql+asyncpg://bodha_app:…@<endpoint>:5432/bodha?ssl=require`, the schema owner; `DATABASE_URL` is used when unset) | | | yes | secret |
| `RUNTIME_DATABASE_PASSWORD` (the `bodha_runtime` password; read only by migration 0015, which creates or updates the role) | | | yes | secret |
| `DATABASE_CA_FILE` (the RDS bundle in the image, `/app/rds-global-bundle.pem`; set on every API-image task while `database_tls_verify = true`) | yes | yes | yes | plain |
| `APP_VERSION` (the image tag, recorded on every analysis) | yes | yes | | plain |
| `RETENTION_DAYS` (optional; days a closed practice's records are kept before HQ may purge them, and the floor of the access-log purge; default and minimum 2557) | yes | yes | | plain |
| `SECRET_KEY` | yes | yes | yes | secret |
| `MFA_ENCRYPTION_KEY` | yes | | | secret |
| `CLEARINGHOUSE_ENCRYPTION_KEY` (Fernet; seals each practice's clearinghouse password or private key; a comma-separated list rotates) | yes | yes | | secret |
| `CLEARINGHOUSE_TIMEOUT_SECONDS` (optional; 5 to 120, default 30) | yes | yes | | plain |
| `EHR_KEY_ENCRYPTION_KEY` (Fernet keys, comma-separated for rotation, that seal each practice's EHR private key; empty keeps the EHR connection unavailable, [0060](decisions/0060-ehr-connection-over-fhir.md)) | yes | yes | | secret |
| `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_SECRET`, `YAHOO_CLIENT_SECRET` | yes | | | secret |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | yes | yes | | secret |
| `BILLING_GRACE_DAYS` | yes | yes | | plain |
| `GOOGLE_CREDENTIALS_JSON` (the Vertex AI service account credential) | | yes | | secret |
| `GEMINI_BACKEND=vertex`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | | yes | | plain |
| `APP_URL=https://www.bodhaai.co`, `ADMIN_URL=https://admin.bodhaai.co`, `COOKIE_SECURE=true`, `APP_ENVIRONMENT=production` | yes | yes | | plain |
| `GOOGLE_CLIENT_ID`, `MICROSOFT_CLIENT_ID`, `MICROSOFT_TENANT`, `YAHOO_CLIENT_ID` | yes | | | plain |
| `GOOGLE_PICKER_APP_ID` (the Cloud project number; tfvar `google_picker_app_id`, empty leaves Google Drive off) and `GOOGLE_PICKER_API_KEY` (secret `bodha/staging/google-picker-api-key`, made by hand; [OPERATIONS](OPERATIONS.md#google-drive-set-up-the-picker)) | yes | | | plain, secret |
| `DRIVE_TOKEN_ENCRYPTION_KEY` (Fernet keys, comma-separated for rotation, that seal each person's Google Drive refresh token; empty, or no `GOOGLE_CLIENT_SECRET`, leaves Google Drive off, [0132](decisions/0132-lasting-drive-connection-and-folders.md)) | yes | | | secret |
| `GOOGLE_DRIVE_REDIRECT_URI` (optional; the code exchange's `redirect_uri`, default the scheme and host of `APP_URL`; `postmessage` if Google answers `redirect_uri_mismatch`; tfvars `google_drive_redirect_uri`) | yes | | | plain |
| `SELF_SIGNUP_ENABLED`, `TRIAL_DAYS`, `TRIAL_SEATS`, `TERMS_URL`, `BAA_URL`, `PRIVACY_URL`, `AGREEMENT_VERSION` | yes | | | plain |
| `S3_BUCKET`, `S3_REGION`, `S3_SERVER_SIDE_ENCRYPTION=` (empty) | yes | yes | | plain |
| `SIGNING_KEY_ID` (the ARN of the `ECC_NIST_P256` `SIGN_VERIFY` KMS key that seals signed records) | yes | | | plain |
| `EMAIL_TRANSPORT=ses`, `SMS_TRANSPORT=sns`, `SNS_ORIGINATION_NUMBER`, `MAIL_FROM`, `AWS_MESSAGING_REGION`, `SES_CONFIGURATION_SET` | yes | yes | | plain |
| `GEMINI_MODEL`, `MODEL_PRICES` | | yes | | plain |
| `GEMINI_INPUT_TOKENS` (optional; the model's input window, default 1048576) and `GEMINI_PDF_PAGES` (optional; the pages of one PDF the model reads, default 1000): a note over either fails as "Too long to read" before it is sent ([0114](decisions/0114-note-size-assignment-and-cost-alert.md)) | | yes | | plain |
| `TEXT_MODEL_TIMEOUT_SECONDS` (optional; one rule draft's model call on the API, default 40, at most 50, so the answer comes well inside CloudFront's 60 s) and `TEXT_MODEL_THINKING_BUDGET` (optional; default 1024) ([0123](decisions/0123-google-drive-and-project-rules.md)) | yes | | | plain |
| `FILE_READ_MODEL` (optional; the model that reads each uploaded file's fields, default the flash model), `FILE_READ_TIMEOUT_SECONDS` (optional; one file's call, default 20, at most the in-request limit), `FILE_READ_THINKING_BUDGET` (optional; default 0) and `FILE_READ_CONCURRENCY` (optional; calls at once in one request or intake poll, default 8, 1 to 32) ([0135](decisions/0135-gemini-reads-upload-fields.md)) | yes | yes | | plain |
| `GEMINI_TIMEOUT_SECONDS` (optional; one Gemini call, default 180) and `AI_JOB_TIMEOUT_SECONDS` (optional; one read, default 1200, kept at least four times the call limit plus room for the PDF: a read makes two calls and a timed-out call is tried twice) ([0124](decisions/0124-reading-reliability.md)) | | yes | | plain |
| `AI_WORKERS` (reads at once in one process; default 8, 16 on the worker and the reader), `WORKER_ROLE` (`all`, the default: reads and every scheduled job; `reader`: reads only; with `all`, up to two of the reads split files that hold several notes, [0173](decisions/0173-files-that-hold-several-notes.md)), `DATABASE_POOL_SIZE` and `DATABASE_MAX_OVERFLOW` (the connections one process may hold; default 5 and 10, which the api keeps; 23 and 0 on the worker, 16 and 0 on the reader; the process refuses to start below `AI_WORKERS`, plus 7 with `WORKER_ROLE=all`), `DATABASE_POOL_TIMEOUT_SECONDS` (default 30) ([0111](decisions/0111-parallel-reading.md)) | | yes | | plain |
| `DOCUMENT_PROCESSES` (Word, PDF and mail files opened at once in one process, 1 to 8; default 2, [0153](decisions/0153-limits-on-reading-files-and-requests.md)) | yes | yes | | plain |
| `OCR_BACKEND` (optional; `textract`, the default, reads scanned pages in `S3_REGION`; `fake` reads nothing and is refused when `APP_ENVIRONMENT` is `production`, [0096](decisions/0096-highlights-on-scanned-pdfs.md)) | | yes | | plain |
| `EMAIL_INTAKE_DOMAIN` (the intake host, `intake.bodhaai.co`; empty keeps email intake unavailable, [0046](decisions/0046-email-intake.md)) | yes | yes | | plain |
| `SPECIALTY_PRESETS` (the practice ids, comma separated, that have codes and rules by specialty, or `all`; empty, the default, keeps them off, [0174](decisions/0174-a-practice-edits-the-preset-of-a-specialty.md)) | yes | yes | | plain |
| `EMAIL_INTAKE_BUCKET` (the bucket SES writes raw mail into, `bodha-staging-mail-inbound-<account>`; empty reads `ses-inbound/` in `S3_BUCKET`) | yes | yes | | plain |
| `SENTRY_DSN` (optional; empty keeps error tracking off, [Error tracking](#error-tracking-sentry)) | yes | yes | | secret |
| `FORWARDED_ALLOW_IPS=<VPC CIDR>`, `WEB_CONCURRENCY=1` | yes | | | plain |

The `web` service needs `SITE_URL=https://www.bodhaai.co` and `ADMIN_URL=https://admin.bodhaai.co` as
well (read at request time; see [HQ on its own host](#hq-on-its-own-host)), `APP_ENVIRONMENT`, the
`APP_VERSION` the release writes, and optionally `WEB_SENTRY_DSN` (secret).

With `APP_ENVIRONMENT=production` the API refuses to start without `SIGNING_KEY_ID`; elsewhere an unset
key seals with a fixed development key that production never accepts
([0040](decisions/0040-e-signatures-and-sealed-records.md)). The key's region is read from its ARN. The
task role needs `kms:Sign`, `kms:Verify` and `kms:GetPublicKey` on that key and nothing else on it.

`S3_SERVER_SIDE_ENCRYPTION` must be empty on AWS: the app then sends no encryption header and the
bucket's default SSE-KMS key applies. The default `AES256` would store objects under SSE-S3 instead,
and `aws:kms` without a key id would use the AWS managed key rather than the bucket's key. No
`S3_ENDPOINT_URL`, `AWS_ENDPOINT_URL` or access keys on AWS: the task role supplies credentials.
`ssl=require` in the database URLs encrypts the connection. With `DATABASE_CA_FILE` set, the engine, the
migrations and `app.scripts.runtime_password` also check the server's certificate against that bundle and its name
against the endpoint (verify-full), whatever the URL says; a missing file stops the task at start. Blank, the URL
alone decides, so the secrets need no change ([0147](decisions/0147-infrastructure-fixes-of-17-december.md)).

### Model prices

What each review costs is worked out when it is stored ([0035](decisions/0035-model-spend-per-provider.md))
and shown on HQ's Spend page.

| Setting | Default | Meaning |
|---|---|---|
| `MODEL_PRICES` | `{"gemini-3.8-flash": {"input": 0.75, "output": 3.75, "later": {"starts": "2027-01-01", "input": 1.50, "output": 7.50}}}` | a JSON object from each model name, exactly as analyses record it, to its price in USD per million input and output tokens (output includes thinking tokens), with an optional later price and its first UTC day. An estimate: set it from Google's current price list for the region and tier in use. A model it leaves out records no cost, the worker logs that model's name once, and HQ's Spend page counts those reviews as without a price. A new price applies to reviews stored after the worker restarts; stored costs keep the price they were stored with |

### Self sign-up and sign-in services

Practices can start a trial on their own ([0026](decisions/0026-self-serve-sign-up.md)).

| Setting | Default | Meaning |
|---|---|---|
| `SELF_SIGNUP_ENABLED` | `true` | `false` answers 404 on `/api/signup` and hides "Start a free trial"; a sign-in service then refuses an email without an account |
| `TRIAL_DAYS` | `14` | the trial ends this many days after sign-up, in the practice's time zone |
| `TRIAL_SEATS` | `5` | seats of a new trial practice |
| `TERMS_URL` | empty | the terms of service, linked from the agreement checkbox |
| `BAA_URL` | empty | the business associate agreement; while empty, the checkbox reads "I will use test data only" |
| `PRIVACY_URL` | empty | the privacy policy, linked when set |
| `AGREEMENT_VERSION` | `unpublished` | stored with each acceptance in `practices.signup`; change it whenever the terms or the BAA change |

With `APP_ENVIRONMENT=production` and self sign-up on, the API refuses to start unless `BAA_URL` and
`TERMS_URL` are set. Set both, or `SELF_SIGNUP_ENABLED=false`, before this release reaches production.
Links must be `https://` (or `http://`) addresses.

A sign-in service is on only when both its client id and secret are set. Register
`{APP_URL}/api/auth/{provider}/callback` as a redirect URI of each, and, when `ADMIN_URL` is set,
`{ADMIN_URL}/api/auth/{provider}/callback` as a second one on the same client: a sign-in sends the
callback of the host it started on.

| Environment | Google | Microsoft | Yahoo |
|---|---|---|---|
| Local | `http://localhost:3000/api/auth/google/callback` | `http://localhost:3000/api/auth/microsoft/callback` | https only: a TLS tunnel's address + `/api/auth/yahoo/callback` |
| Local, HQ host | `http://admin.localhost:3000/api/auth/google/callback` | `http://admin.localhost:3000/api/auth/microsoft/callback` | https only, as above |
| Production | `https://www.bodhaai.co/api/auth/google/callback` | `https://www.bodhaai.co/api/auth/microsoft/callback` | `https://www.bodhaai.co/api/auth/yahoo/callback` |
| Production, HQ host | `https://admin.bodhaai.co/api/auth/google/callback` | `https://admin.bodhaai.co/api/auth/microsoft/callback` | `https://admin.bodhaai.co/api/auth/yahoo/callback` |

Google accepts `http://` redirect URIs only for `localhost`; if it refuses `http://admin.localhost:3000`,
test Google on the HQ host through a TLS tunnel as for Yahoo.

- Google: an OAuth client of type "Web application"; scopes `openid email profile`.
- Microsoft: an Entra ID app registration for "accounts in any organizational directory and personal
  Microsoft accounts" (`MICROSOFT_TENANT=common`; `organizations`, `consumers` or one tenant id narrow
  it), a client secret, and the optional ID token claims `email` and `xms_edov`. Without `xms_edov` only
  personal Microsoft accounts are trusted.
- Yahoo: an app with OpenID Connect permissions `openid`, `email` and `profile`. A Yahoo ID token counts only
  with `email_verified` true.

### Organizations and email domains

No setting is needed ([0044](decisions/0044-organizations-and-domain-join.md)). The API resolves TXT
records for domain claims through the system's DNS servers (the VPC resolver on AWS), so its tasks need
ordinary DNS. A claim verified by email sends a link to `admin@`, `administrator@`, `hostmaster@`,
`postmaster@` or `webmaster@` the domain, so SES must be out of its sandbox to reach those mailboxes.
Combined billing uses the same Stripe prices per chart, one subscription item for each tier and rate
among the combined practices; the checkout of an organization returns to
`{APP_URL}/organizations/{id}/plan`, and webhooks need no new events.

### HQ on its own host

The HQ console moves to `ADMIN_URL` while practices stay on `APP_URL`
([0033](decisions/0033-hq-on-its-own-host.md)). One person may hold an HQ account and a practice account
under the same email and the same Google, Microsoft or Yahoo account, and signs in to each on its own host.

| Setting | Where | Default | Meaning |
|---|---|---|---|
| `ADMIN_URL` | `api`, `worker`, `web`, one-off tasks | empty | the HQ host, for example `https://admin.bodhaai.co` (no path). Empty keeps HQ on `APP_URL` as before. Must name a different host from `APP_URL` |
| `SITE_URL` | `web` | `http://localhost:3000` | the main host; the web server sends practice pages opened on the HQ host there |
| `FORWARDED_ALLOW_IPS` | `api` | `127.0.0.1` | also decides whether the API believes `X-Forwarded-Host` (above) |

- The HQ host must reach the same `web` and `api` services as the main host, with `/api/*` to `api`, and
  the API must see the browser's host: forward the viewer's `Host` header from the CDN and the load
  balancer. The certificate must cover both hosts.
- On the HQ host only HQ accounts sign in, and only `/hq`, `/sign-in`, `/forgot-password` and
  `/set-password` are served (`/` goes to `/hq`; other pages go to `SITE_URL`). On the main host only
  practice accounts sign in and `/hq` goes to `ADMIN_URL`. Self sign-up exists only on the main host.
- Session cookies carry no `Domain`, so the two hosts never share a session. HQ users sign in again once
  when `ADMIN_URL` is first set, because their session cookie belongs to the main host.
- Every HQ account needs two-step verification and is signed out after 7 days without use ([0063](decisions/0063-longer-sign-in.md)).
- Invite, resend and deactivate HQ accounts on `/hq/team`, or from a one-off task with the API image:
  `python -m app.scripts.invite_hq "Full Name <email>" ["Full Name <email>" ...]`. It reads its settings
  from the environment (the `api` task's settings, with `ADMIN_URL`), invites new people, resends pending
  invites, renames an existing HQ account whose name differs (the bootstrap account is "Bodha Admin")
  and leaves active accounts alone, printing one line per person with no email, password or token.
- An HQ invite or password reset sent before `ADMIN_URL` was set links to the main host, where it no
  longer works; send it again.

### Plans and billing settings

Paid practices pay per chart through Stripe, at the rate of their service tier
([0074](decisions/0074-per-chart-billing.md), [0095](decisions/0095-two-plans.md)): Complete 50 cents,
Enterprise at a rate HQ arranges, and Coding 20 cents for practices still on it. Card checkout is offered when the Stripe key and webhook secret are set;
with neither set, `/settings/plan` shows the tiers without a way to pay and HQ sets plans by hand as
before. PayPal is offered next to the card once its client id, secret and webhook id are set
([0076](decisions/0076-paypal-charged-monthly-from-a-saved-account.md)): the practice saves its PayPal
account once, and the worker charges it at the start of each month for the charts read in the month before.

| Setting | Default | Meaning |
|---|---|---|
| `STRIPE_SECRET_KEY` | empty | the restricted or secret API key (`sk_live_…`, `sk_test_…` in test mode) |
| `STRIPE_WEBHOOK_SECRET` | empty | the signing secret of the webhook endpoint (`whsec_…`) |
| `STRIPE_PORTAL_CONFIGURATION` | empty | the customer portal configuration for Bodha (`bpc_…`); needed when the Stripe account serves other products, so the portal shows only Bodha's subscriptions and branding |
| `PAYPAL_CLIENT_ID` | empty | the REST app's client id |
| `PAYPAL_CLIENT_SECRET` | empty | the REST app's secret (the `paypal-client-secret` secret) |
| `PAYPAL_WEBHOOK_ID` | empty | the id of the webhook PayPal shows for the endpoint below |
| `PAYPAL_ENVIRONMENT` | `sandbox` | `sandbox` or `live` |
| `BILLING_GRACE_DAYS` | `7` | days of access after a failed payment (0 to 60) |

The prices are not settings: the app finds them by lookup key. The worker needs the same Stripe
settings as the API: every five minutes it sends the charts read since the last run to Stripe as meter
events.

### Set up Stripe

Rates must match `TIER_RATES_CENTS` in `backend/app/models/service_tiers.py`; change both together. The app
refuses a price whose amount is not the chart's rate, so a mismatch stops checkouts and charts instead of
billing the wrong amount.
Do everything in Stripe test mode first (a checkout, a month of reported charts with a test clock, a
failed payment and a cancellation), then repeat in live mode.

1. Billing, Meters: create three meters, sum aggregation, customer mapping by id on the payload key
   `stripe_customer_id`, value key `value`, with the event names `bodha_chart_coding`,
   `bodha_chart_queries` and `bodha_chart_complete`.
2. Products: create **Bodha Assure Coding**, **Bodha Assure Queries** and **Bodha Assure Complete**
   (metadata `app` `bodha-assure`, `tier` the tier) and on each a monthly usage-based price in USD on its
   meter, per unit: 0.20, 0.50 and 0.50, with the lookup keys `bodha_chart_coding`, `bodha_chart_queries`
   and `bodha_chart_complete` and the same `tier` metadata. Only Complete is sold; Coding stays for the
   practices on it and Queries for charts read before 0040. The live account began with Complete at 0.75;
   [Two plans](#two-plans) moved `bodha_chart_complete` to 0.50 on the same meter. A rate HQ arranges gets its own meter and
   price, created by the app on first use under the tier's product (`bodha_chart_<tier>_<cents>c`).
3. Settings, Billing, Customer portal: turn on update payment method, view invoice history and cancel
   subscriptions (at the end of the billing period); leave plan switching off (the tier is changed in
   Bodha). Set the default return link to `{APP_URL}/settings/plan` (Bodha also passes it with each
   portal session).
4. Settings, Billing, Subscriptions and emails: turn on Smart Retries and choose to mark the
   subscription unpaid or cancel it after the last retry; send failed-payment emails.
5. Developers, Webhooks: add the endpoint `{APP_URL}/api/billing-webhooks/stripe` (for example
   `https://www.bodhaai.co/api/billing-webhooks/stripe`) with exactly these events:
   `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`. Copy its signing secret
   into `STRIPE_WEBHOOK_SECRET`.
6. Developers, API keys: put the secret key (or a restricted key with write access to Checkout
   Sessions, Customer portal, Subscriptions, Subscription items, Prices, Meters and Meter events) in
   `STRIPE_SECRET_KEY`.

Webhooks reach the API through the web server's `/api` proxy, which passes the body unchanged. The local
address (`http://localhost:3000`) is not reachable from Stripe: use the Stripe CLI
(`stripe listen --forward-to localhost:3000/api/billing-webhooks/stripe`, which prints a `whsec_…` for
`STRIPE_WEBHOOK_SECRET`). Nothing about a patient is ever sent: only the admin's email, the practice or
organization id, the tier and, for each chart, a meter event named by an opaque id.

### Two plans

Moving to two plans ([0095](decisions/0095-two-plans.md)) is one release and one change to Stripe made by
hand, in this order. The release before it keeps the 75 cent price id it found under `bodha_chart_complete`;
a task of that release that sends a chart after the tool has replaced a subscription's 75 cent item adds that
item back beside the 50 cent one, and both bill every chart. So the worker, the only process that sends
charts, is stopped before the release and started again only after the tool has run. Do it at a quiet hour:
notes uploaded while the worker is stopped wait in the queue and are read when it starts again.

1. **Before.** `tofu apply` in `infra/tofu/envs/production` ([infra/tofu/README.md](../infra/tofu/README.md)):
   the Textract permission, the `Terms 1.5, BAA 1.2` agreement label and the task definitions. Apply sets the
   worker's and the reader's desired counts back to one, so never apply while they are stopped. Then a dry run of the
   tool against the live account: set `STRIPE_SECRET_KEY` to the live secret key in the shell (never on the
   command line or in a file) and run `backend/.venv/Scripts/python.exe tools/stripe_plans/move_to_two_plans.py`
   from the repository root. It changes nothing and prints the Complete price (or that it will be created),
   the price the lookup key names, the retired prices and one line per subscription: replace the 75 cent
   item, add the 50 cent Complete price beside a Coding and feedback item, hold one that already bills the
   Complete meter twice (leave it one item on that meter in the Dashboard before step 4), or nothing to move.
2. **Send every recorded chart, then stop the worker.** In a break-glass `psql` session
   ([OPERATIONS](OPERATIONS.md#where-to-look)), count the charts recorded and not yet sent:

   ```sql
   SELECT count(*) FROM chart_usages u
   WHERE u.processor = 'stripe'
     AND NOT EXISTS (SELECT 1 FROM chart_usage_sends s WHERE s.usage_id = u.id AND s.outcome IN ('sent', 'skipped'))
     AND (SELECT count(*) FROM chart_usage_sends s WHERE s.usage_id = u.id AND s.outcome = 'failed') < 10;
   ```

   While it is above 0, wait for the next worker run (every five minutes) and count again; a count that does
   not fall means sends are failing (`a chart read was not reported yet` in `/bodha-staging/worker`). At 0,
   stop the reader's scaling, the worker and the reader so the old release reads, records and sends nothing more:

   ```
   aws application-autoscaling register-scalable-target --service-namespace ecs \
     --scalable-dimension ecs:service:DesiredCount --resource-id service/bodha-staging/reader \
     --suspended-state DynamicScalingInSuspended=true,DynamicScalingOutSuspended=true,ScheduledScalingSuspended=true
   aws ecs update-service --cluster bodha-staging --service worker --desired-count 0
   aws ecs update-service --cluster bodha-staging --service reader --desired-count 0
   aws ecs wait services-stable --cluster bodha-staging --services worker reader
   ```

   Count once more. Above 0 means a chart was read between the two counts: start both again (step 5's
   commands), wait five minutes and repeat this step.
3. **Release** as usual (the commit on the private origin's `main`; `deploy.yml` runs `release.sh`). The
   migrate task runs 0038 to 0041 (0040 moves Coding and feedback practices to Complete). `release.sh`
   registers new task definitions and updates the services without touching their desired counts, so the
   worker stays at 0. Then, in the break-glass session, `SELECT count(*) FROM practices WHERE service_tier =
   'queries';` must answer 0. A practice the release before put on Coding and feedback while it still served
   during the restart is moved the way 0040 moves it (the [follow-up release](#follow-up-release) uses the
   same query if 0043 stops on one):

   ```sql
   WITH moved AS (
     UPDATE practices SET service_tier = 'complete' WHERE service_tier = 'queries' RETURNING id, chart_rate_cents
   )
   INSERT INTO activity (id, actor_id, actor_name, action, practice_id, detail, changes)
   SELECT gen_random_uuid()::text, NULL, 'Bodha', 'service tier changed', id,
          'complete, ' || coalesce(chart_rate_cents, 50) || ' cents per chart',
          '[{"field": "service_tier", "before": "queries", "after": "complete"}]'::jsonb
   FROM moved;
   ```
4. **Move Stripe.** Run the tool without `--apply` and read it, then with `--apply`. It creates the 50 cent
   price on Complete's meter without a lookup key, moves each subscription (read again just before it changes,
   with no invoice at that moment), and only then moves `bodha_chart_complete` to the new price. A subscription
   Stripe refuses, or one that bills the Complete meter twice, is listed as held; the lookup key then stays
   where it was (new Complete checkouts answer "try again" until it moves), the tool says how to finish and
   exits with 1. Fix what it names in the Dashboard and run `--apply` again: it creates nothing twice, retries
   what is left and moves the key on the first run that holds none. Then run it once more without `--apply`:
   every subscription reads "nothing to move" and the lookup key names the 50 cent price. No price id goes into
   settings or `tfvars`; the app finds the new price by its lookup key.
5. **Start the worker** at its usual one task (`desired_counts` in `infra/tofu/envs/production/main.tf`) and resume
   the reader's scaling:

   ```
   aws ecs update-service --cluster bodha-staging --service worker --desired-count 1
   aws ecs wait services-stable --cluster bodha-staging --services worker
   aws application-autoscaling register-scalable-target --service-namespace ecs \
     --scalable-dimension ecs:service:DesiredCount --resource-id service/bodha-staging/reader \
     --suspended-state DynamicScalingInSuspended=false,DynamicScalingOutSuspended=false,ScheduledScalingSuspended=false
   ```

   Every five minutes the worker logs `chart reads reported` with the counts `sent`, `failed`, `skipped`, `given_up`,
   `waiting` and `unsent`. In CloudWatch Logs Insights on `/bodha-staging/worker`:

   ```
   filter message = "chart reads reported"
   | fields @timestamp, level, sent, failed, skipped, waiting, unsent
   | sort @timestamp desc
   | limit 12
   ```

   Charts are being sent when `sent` counts the charts read since the start, `failed` and `waiting` stay 0
   and `unsent` falls to 0 (the step 2 count says the same). A waiting chart is held for a price that is not
   ready (the lookup key has not moved, or its subscription still bills the Complete meter at another price):
   a dry run of the tool shows which.

The 75 cent price is left active without a lookup key; archive it in the Dashboard once a dry run lists no
subscription on it.

### Follow-up release

The release after Two plans runs migrations 0042 and 0043, again with the worker stopped (its reminders and
expiries read and change provider requests) and at a quiet hour:

1. **Stop the worker and the reader** with the commands of Two plans step 2 (no chart count is needed).
2. **Release** as usual. The migrate task runs 0042 and then 0043 in one transaction. 0042 lets a provider
   request carry no sender when Bodha sent it ([OPERATIONS](OPERATIONS.md#migration-0042-requests-bodha-sent))
   and locks `addendum_requests` until the commit. 0043 counts the practices on Coding and feedback and, with
   none, replaces the practices' tier check with one that allows only Coding and Complete; it is last, so its
   exclusive lock on `practices` is held only for its own steps and the commit (it waits at most 30 seconds
   for the lock). If 0043 stops with a count, nothing is changed: move those practices with the query in Two
   plans step 3 and release again. A request caught between the two locks can end the migrate task with
   "deadlock detected"; nothing is changed either, so release again. Until the restart ends, a task of the
   release before answers 500 for a note with a request Bodha sent (it reads `sent_by` as always set); only
   a provider choosing **Add an addendum** in those minutes creates one, which is accepted
   ([0103](decisions/0103-small-items-of-6-december.md)).
3. **Start the worker and the reader** with the commands of Two plans step 5.

### Set up PayPal

PayPal cannot meter usage, so Bodha keeps the subscription itself: at checkout the practice (or the
organization) approves saving its PayPal account for later payments (Vault v3, unscheduled, merchant
initiated), and once a month the worker charges that saved account through the Orders API for each
practice's charts of the month before, at each chart's own rate. Do it in the sandbox first (save an
account, close a month, a declined charge, a cancellation), then live.

1. The PayPal business account must have Vault ("save PayPal for future payments", reference
   transactions for the Orders API) enabled; ask PayPal support to turn it on for the live account.
2. Apps & Credentials: create a REST app with Vault and Accept payments; copy its client id into
   `PAYPAL_CLIENT_ID` and its secret into the `paypal-client-secret` secret.
3. Webhooks: add `{APP_URL}/api/billing-webhooks/paypal` with `VAULT.PAYMENT-TOKEN.DELETED`,
   `PAYMENT.CAPTURE.COMPLETED`, `PAYMENT.CAPTURE.DENIED` and `PAYMENT.CAPTURE.DECLINED`; copy its id into
   `PAYPAL_WEBHOOK_ID`.
4. Set `PAYPAL_ENVIRONMENT` to `live` for the live app. PayPal plan ids (`PAYPAL_PLAN_*`) are not read,
   and `infra/tofu` no longer sets them or the Stripe price ids.

A declined charge is tried again a day later; after the third decline the subscription is past due and
the grace period applies. A payer who removes Bodha in PayPal's automatic payments page ends the
subscription; charts read since the last charge are then not charged. PayPal sends the payer a receipt for
each charge; Bodha sends no invoice of its own yet.

### Database: RDS for PostgreSQL 17

- Multi-AZ deployment, Graviton general-purpose instance (`db.m7g.large` covers the target), gp3
  storage with autoscaling, storage and Performance Insights encrypted with a customer managed KMS
  key, deletion protection, `rds.force_ssl=1`, automatic minor version upgrades in the maintenance
  window.
- Automated backups give point-in-time restore over their window; AWS Backup keeps a monthly snapshot
  for seven years (Backups, below).
- The master user's password is managed by RDS in Secrets Manager and used only by people. `bodha_app`
  owns the schema and runs migrations (`MIGRATION_DATABASE_URL`). The `api` and `worker` services
  connect as `bodha_runtime` (`DATABASE_URL`), which migration 0015 creates when the `migrate` task has
  `RUNTIME_DATABASE_PASSWORD` (use letters and digits only; the migration writes a SCRAM-SHA-256
  verifier, so the password itself never appears in SQL), and which may only read and insert, update
  tables that are not append-only, delete credentials (sessions, sign-in links, recovery codes,
  rate-limit events, sign-in identities) and practice configuration lists, and run the two purge
  functions, which refuse anything younger than 2557 days. It cannot truncate, alter the schema or
  bypass the immutability triggers ([0038](decisions/0038-seven-year-retention-and-tamper-evidence.md)).
  Order of the first release with the role: store both secrets, run `migrate` with
  `MIGRATION_DATABASE_URL` and `RUNTIME_DATABASE_PASSWORD`, then point `DATABASE_URL` of `api` and
  `worker` at `bodha_runtime` and deploy them. To rotate the password, store the new one and run a
  migration with it set, or `ALTER ROLE bodha_runtime PASSWORD …` as `bodha_app` in a recorded session,
  then redeploy `api` and `worker`.
- Parameter group: `log_parameter_max_length=0`, `log_parameter_max_length_on_error=0` and `log_error_verbosity=terse`
  (which leaves out the DETAIL line that would show a refused row), and no
  `log_statement=all`, so query parameters (patient data) never reach the database logs.
  `log_min_duration_statement=1000` is safe with those set.
  `jit=0`, RDS's `postgres17` default, set explicitly: compiling a plan cost seconds per call on the bulk audit lists
  in CI's database and saves nothing on queries this size ([0133](decisions/0133-ten-thousand-notes-and-idle-cost.md)).
  A dynamic parameter, applied without a restart.
  `log_connections=1`, `log_disconnections=1` and `shared_preload_libraries=pg_stat_statements,pgaudit` wait for the
  next reboot (`pending-reboot`). pgaudit logs nothing by default; only `bodha_breakglass`, the role a person uses in
  a break-glass session, is set to `pgaudit.log = 'all'` (OPERATIONS, Break-glass SQL). The `postgresql` log is
  exported to `/aws/rds/instance/bodha-staging/postgresql`, encrypted with the data key and kept 2557 days; it holds
  what people typed in those sessions, so it is treated as PHI.
- Connections ([0111](decisions/0111-parallel-reading.md)): each API process holds up to 15 (the default pool,
  5 and 10 overflow). A reader holds up to `AI_WORKERS`, and the worker `AI_WORKERS` plus 7 for its jobs: two shared
  job slots of two connections, and evaluation, queue metrics and stale read recovery with one each. No read holds one while the model reads. Production's `db.t4g.micro` has about 80
  (`SHOW max_connections`), about 75 after the administrators' reserve. The built stack holds at most 54
  (15 + 23 + 16), and 69 during a release while two api tasks overlap. `reader_max` refuses more readers than
  fit: 30 + 23 + 16 a reader, one break-glass session and the 5 reserves must stay within `database_max_connections`,
  so 79 or 80 allows one. The reference fleet at its maximum size (six
  api tasks, a worker and four readers at 16 reads) holds 90 + 23 + 64 = 177, which needs `max_connections` of
  about 200: `db.m7g.large` has far more. Never add a reader task to `db.t4g.micro`.

### Object storage: S3

- One bucket per environment, Block Public Access on (all four settings), Object Ownership
  "bucket owner enforced", versioning on, S3 Object Lock in governance mode with a default retention
  of seven years, so no object version can be removed before then without the separate
  `s3:BypassGovernanceRetention` permission, which no task role holds.
- Default encryption SSE-KMS with a customer managed key and S3 Bucket Keys.
- Bucket policy: deny any request without TLS (`aws:SecureTransport` false), and deny
  `s3:PutObject` whose `s3:x-amz-server-side-encryption` is `AES256`, so a wrong setting fails
  loudly.
- Lifecycle: abort incomplete multipart uploads after 7 days; move current objects to Standard-IA
  after 90 days; expire noncurrent versions no sooner than 2557 days after they become noncurrent;
  remove expired delete markers. Nothing under `practices/`, `archives/` or `ses-retained/` expires
  before seven years.
- CloudTrail data events for the bucket (reads and writes) to a separate, locked log bucket.
- No CORS configuration is needed: signed PDF links are opened, not fetched.
- The worker deletes, once a day, objects older than 24 hours whose record does not exist (the orphan
  sweep in [ARCHITECTURE.md](ARCHITECTURE.md#records-replaced-pdfs-retention-voids-and-closing-a-practice));
  under Object Lock that only adds a delete marker. It needs no permission beyond its task role's.
- Email intake adds the `ses-retained/` prefix and changes neither the bucket policy nor the key policy.
  SES cannot write into a bucket with an Object Lock default retention, so raw mail lands in a separate
  bucket, `bodha-staging-mail-inbound-<account>` (no Object Lock or versioning, the documents key, TLS
  only, unread objects expire after 14 days; [0046](decisions/0046-email-intake.md)): SES writes
  `ses-inbound/<message id>` there through the role `bodha-staging-ses-receipt` (`s3:PutObject` on
  `ses-inbound/*`, `kms:GenerateDataKey` and `kms:Decrypt` on the documents key, assumable only by SES
  for the intake receipt rule), the function `bodha-staging-ses-intake` puts only `ses-inbound/*.json`,
  and the worker (`s3:GetObject`, `s3:DeleteObject` and `s3:ListBucket` on that bucket through the app
  role) keeps every message under `ses-retained/` in the documents bucket before it deletes the inbound
  objects. OpenTofu builds all of it
  (`email_intake_subdomain`, `email_intake_live`; [infra/tofu/README.md](../infra/tofu/README.md#email-intake)).

### Email: SES

- Verify the sending domain with Easy DKIM (2048-bit), a custom MAIL FROM subdomain so SPF aligns,
  and a DMARC record (`v=DMARC1; p=quarantine; rua=…`, moving to `p=reject` once reports are
  clean).
- Request production access to leave the sandbox before inviting real users.
- A configuration set (`SES_CONFIGURATION_SET`) with bounce and complaint events to an SNS topic or
  CloudWatch; keep the account-level suppression list on.
- Messages contain sign-in links and codes, never patient details.

### Text messages: SNS

- Register an origination identity in AWS End User Messaging SMS: a toll-free number with
  completed toll-free verification, or a 10DLC campaign, for US recipients. Set
  `SNS_ORIGINATION_NUMBER` to that number in E.164 form (`+18885550100`); every text is sent from it.
- Texts are offered only when they can be sent ([0030](decisions/0030-texts-only-when-set-up.md)):
  `SMS_TRANSPORT=sns` with `SNS_ORIGINATION_NUMBER`, or `twilio` with `TWILIO_ACCOUNT_SID`,
  `TWILIO_AUTH_TOKEN` and `TWILIO_FROM`, or any transport with `APP_ENVIRONMENT=development`. Otherwise
  the text choice is hidden, a request to text a provider answers 409, and a provider who prefers texts
  is sent email.
- Move the account out of the SMS sandbox, raise the monthly spend limit from its default, set the
  default message type to transactional, and keep opt-out handling on.

### Secrets: Secrets Manager

The secrets OpenTofu creates, all under `bodha/staging/` (`infra/tofu/modules/data/secrets.tf`; the
generated ones are written once during apply and never appear in a plan or the state):

| Secret | Holds | Read by |
|---|---|---|
| `database-url` | `bodha_app`, the schema owner (generated) | migrate only, as `DATABASE_URL` and `MIGRATION_DATABASE_URL` |
| `runtime-database-url` | `bodha_runtime` (generated) | api, worker, reader and bootstrap as `DATABASE_URL` |
| `runtime-database-password` | the `bodha_runtime` password (generated) | migrate, as `RUNTIME_DATABASE_PASSWORD` |
| `secret-key` | `SECRET_KEY` (generated) | api, worker, migrate, bootstrap |
| `mfa-encryption-key` | `MFA_ENCRYPTION_KEY` (generated) | api |
| `clearinghouse-encryption-key` | `CLEARINGHOUSE_ENCRYPTION_KEY` (generated) | api, worker |
| `ehr-key-encryption-key` | `EHR_KEY_ENCRYPTION_KEY` (generated) | api, worker |
| `drive-token-encryption-key` | `DRIVE_TOKEN_ENCRYPTION_KEY` (generated) | api, once `google_picker_app_id` is set |
| `google-client-secret`, `microsoft-client-secret`, `yahoo-client-secret` | each sign-in service's client secret (put by hand) | api, once that service's client id is set |
| `gemini-api-key` | `GEMINI_API_KEY` (put by hand) | api, worker, reader |
| `stripe-secret-key`, `stripe-webhook-secret`, `paypal-client-secret` | the processors' secrets (put by hand, [infra/tofu/README.md](../infra/tofu/README.md#billing)) | api, worker, reader: the Stripe pair once `billing.stripe` is true, the PayPal secret once `paypal_client_id` is set |
| `sentry-dsn`, `web-sentry-dsn` | only while `sentry_dsn` or `web_sentry_dsn` is set | api, worker and reader as `SENTRY_DSN`; web as `WEB_SENTRY_DSN` |
| `bootstrap-hq` | the first HQ account's email and generated password | the bootstrap task |
| `break-glass-database-password` | the `bodha_breakglass` password (generated) | the break-glass task as `PGPASSWORD`; set on the role once with `\password` (OPERATIONS, Break-glass SQL, once) |

The reference design adds `google-credentials` (the Vertex AI service account, read by the worker as
`GOOGLE_CREDENTIALS_JSON`), which OpenTofu does not create yet.

Encrypt every secret with a customer managed key and inject them through the task definition's
`secrets` (`valueFrom` the secret ARN), never as plain environment values. Tasks read secrets at
start, so a changed secret takes effect on the next deployment. Rotating `SECRET_KEY` signs everyone
out; rotating `MFA_ENCRYPTION_KEY` or `CLEARINGHOUSE_ENCRYPTION_KEY` follows its runbook
(`docs/OPERATIONS.md`); losing `CLEARINGHOUSE_ENCRYPTION_KEY` means every practice enters its
clearinghouse password or key again. `EHR_KEY_ENCRYPTION_KEY` rotates the same way (new key
first in the list, the old one after it, redeploy api and worker); losing it means every practice
creates a new EHR key and registers it with its vendor again. A service account key is rotated every 90
days (add the new key, store it, redeploy `worker`, delete the old key). Workload identity
federation removes the key, but Google's AWS credential source reads EC2 instance metadata, which
Fargate tasks do not have, so it needs a credential supplier the adapter does not provide.

### Logs, metrics and alarms: CloudWatch

- Log groups `/bodha-staging/api`, `/worker`, `/reader`, `/web`, `/migrate`, `/bootstrap` and the intake function's
  `/aws/lambda/bodha-staging-ses-intake`, kept seven years (2557 days); the reference also encrypts them
  with KMS. `/bodha-staging/break-glass` (exec sessions) and `/aws/rds/instance/bodha-staging/postgresql` (the
  database log, connections and pgaudit included) are already encrypted with the data key, whose policy lets
  CloudWatch Logs use it for Bodha's log groups only. The PHI access log lives in Postgres (`access_log`), kept for each practice's retention
  period (7 to 10 years) and hash-chained.
- CloudTrail records management events for the account except KMS reads, and data events for the documents
  bucket, to a separate locked log bucket kept seven years. KMS writes (key policy changes, grants, scheduled key
  deletion) stay in; KMS reads (`Decrypt`, `Encrypt`, `GenerateDataKey`) are left out because the account's other
  trail, `chartmate-audit`, already records every management event, KMS included; a second copy is billed per event
  and cost about $32 a month, almost all of it another application's KMS decrypts. Three advanced event selectors
  express it: management events from every source but KMS, management writes from every source, and the documents
  bucket's objects.
- Metric filters: `{ $.logger = "bodha.access" && $.status >= 500 }` on the API group and
  `{ $.level = "ERROR" }` on the worker and reader groups.
- Alarms, all to one SNS topic for the on-call rota (alarm text names metrics, never data):

| Alarm | Condition |
|---|---|
| API 5xx rate | ALB `HTTPCode_Target_5XX_Count / RequestCount` for the `api` target group above 2% for 5 minutes |
| Unhealthy targets | `UnHealthyHostCount` above 0 for 5 minutes, per target group |
| Worker failures | worker `ERROR` lines: 3 or more in 15 minutes |
| Worker down | `RunningTaskCount` of `worker` below 1 for 3 minutes, or `QueuedAnalyses` missing for 5 minutes (missing data is breaching) |
| Reader down | `RunningTaskCount` of `reader` below its desired count for 3 minutes |
| Queue age | `QueuedAnalyses` (Maximum) above 0 while `RunningAnalyses` is 0 for 10 minutes, or above 100 for 30 minutes |
| Security change | EventBridge: a change to Bodha's keys, bucket policies or trail, or a command run in a container |
| Backup failed | EventBridge: a backup job to the records vault that failed, was aborted or expired |
| Mail intake | `Errors` of the intake function above 0 |
| Audit chains | `BrokenAuditChains` above 0, or no check for two days |
| Database | `CPUUtilization` above 80%, `FreeStorageSpace` below 20%, `DatabaseConnections` above 80% of the limit |

### Error tracking (Sentry)

Off until a DSN is set ([0047](decisions/0047-error-tracking-off-until-configured.md)). Without
`SENTRY_DSN` the api and worker never start the SDK; without `WEB_SENTRY_DSN` the web server never loads
it and the browser never receives it.

1. Legal first, because Sentry becomes a subprocessor the moment a DSN is set: add Sentry (Functional
   Software, Inc.) to the "Service providers that do not receive PHI" table in
   `frontend/src/features/legal/content/subprocessors.ts` (purpose: error tracking; data: exception types
   and stack frames, release and environment, with messages, request data and user details removed;
   location: the region of the Sentry organization), raise its `version` and `updated` date, release it,
   and email customer administrators the notice the page promises before going further.
2. In Sentry, create one project for Python (FastAPI) and one for Next.js in a US organization, turn on
   the organization's data scrubbing and IP address scrubbing, and copy each project's DSN.
3. In `production.auto.tfvars` set `sentry_dsn` (Python) and `web_sentry_dsn` (Next.js) and apply. OpenTofu
   stores them as `bodha/staging/sentry-dsn` and `bodha/staging/web-sentry-dsn` and adds `SENTRY_DSN` to the
   api and worker task definitions and `WEB_SENTRY_DSN` to the web one.
4. Re-run `deploy.yml` for the current SHA: the new secrets are in new task definitions, which only a release puts
   in effect. Events carry `APP_VERSION` as the release. The page policy then allows `connect-src` to the DSN's ingest host only.
5. To turn it off, set both back to `""`, apply and re-run the deploy.

### Reader autoscaling

Built today ([0133](decisions/0133-ten-thousand-notes-and-idle-cost.md)): the worker always runs and reads 16 notes
at once; the reader runs only while notes wait. Application Auto Scaling holds the `reader` service between 0 and
`reader_max` tasks with two step policies on the worker's `BodhaCoder` queue metrics (published every minute; Container
Insights stays off):

| Alarm | Condition | Policy |
|---|---|---|
| `bodha-staging-reader-wanted` | `QueuedAnalyses` above 0 for two one-minute periods: the worker's 16 reads are full and notes wait | one more reader, at most every 5 minutes, up to `reader_max` |
| `bodha-staging-reader-idle` | `QueuedAnalyses + RunningAnalyses` at 0 for 15 one-minute periods | no reader, at most every 10 minutes |

Missing data counts as neither, so readers neither start nor stop while the worker is not reporting. The reader
stops only when nothing is queued or being read anywhere, so a scale-in never cuts off a paid model call; a read it
does catch is handed back on SIGTERM and the worker reads it. A new reader on Fargate Spot starts in about a minute.
`reader_max = 0` removes the two policies and alarms and keeps the scaling target with a maximum of 0, so Application
Auto Scaling stops any reader still running and none starts.

The reader runs on Fargate Spot (`spot_reading`, default true); the worker stays on on-demand Fargate, because it
alone sends mail, runs the scheduled jobs and publishes the queue metrics the reader scales on. Spot gives a task
SIGTERM and two minutes; `stopTimeout` is 120 seconds, and a stopped task hands its reads back at once. ECS does not
fall back to on-demand when Spot has no capacity: if the reader cannot start (service events show it), apply with
`spot_reading = false`.

In the reference fleet, with Container Insights on, the reader can instead scale with target tracking on queued
analyses per running reader task:

```json
{
  "TargetValue": 16,
  "CustomizedMetricSpecification": {
    "Metrics": [
      {"Id": "queued", "ReturnData": false,
       "MetricStat": {"Stat": "Maximum", "Metric": {"Namespace": "BodhaCoder", "MetricName": "QueuedAnalyses"}}},
      {"Id": "tasks", "ReturnData": false,
       "MetricStat": {"Stat": "Average", "Metric": {"Namespace": "ECS/ContainerInsights", "MetricName": "RunningTaskCount",
         "Dimensions": [{"Name": "ClusterName", "Value": "bodha-staging"}, {"Name": "ServiceName", "Value": "reader"}]}}},
      {"Id": "backlog", "Expression": "queued / tasks", "Label": "Queued analyses per reader task"}
    ]
  },
  "ScaleOutCooldown": 60,
  "ScaleInCooldown": 600
}
```

Sixteen is about 100 seconds of work for one task with `AI_WORKERS=16`. The worker stays at one task: it
also expires provider requests, sends the providers' morning emails and reminders, sends chart reads to Stripe,
charges PayPal and re-queues reads left by a stopped task. Set the reader maximum so that
`(1 + readers) × AI_WORKERS` stays inside the Gemini quota, and so that each reader's 16 connections fit the
database's `max_connections`. Every periodic job takes an advisory lock or locks the rows it acts on
(`FOR UPDATE SKIP LOCKED`, a per-practice lock for the daily summary, a per-provider lock for the provider
emails), so two worker tasks that overlap never charge, send or claim the same thing twice. On SIGTERM a task hands
its in-flight reads and rule checks back to the queue within 60 seconds, without spending an attempt and keeping
the spend of the calls already made, so deploys do not delay notes
([0136](decisions/0136-a-stop-hands-back-every-read-and-check.md)).

### Releases: migrations first

A commit reaches production only after every CI job passed on it in the public repository and the same commit
was pushed to the private origin ([0146](decisions/0146-releases-gated-on-ci-and-checked-after-rollout.md)):

```mermaid
flowchart TD
    commit["Commit on main"] -->|"git push public"| ci["ankits1802/bodha-coder: ci.yml"]
    ci -->|"green: push the same commit"| origin["CHARTMATE-APP/bodha-coder"]
    origin -->|"push to main"| deploy["deploy.yml from main, production environment"]
    deploy --> gate{"Latest run of every ci.yml job on this commit succeeded?"}
    gate -->|no| refused["Release stops before any AWS access"]
    gate -->|yes| role["bodha-staging-deploy role through GitHub OIDC"]
    role --> built{"Images for this commit already in ECR?"}
    built -->|no| build["Build and push the api and web images, tagged with the commit SHA"]
    built -->|yes| fresh["Role credentials taken again"]
    build --> fresh
    fresh --> register["release.sh: register api, worker, reader, migrate, bootstrap and web from the live task definitions with the new image and APP_VERSION"]
    register --> migrate["Run the migrate task: alembic upgrade head, watched for up to 30 minutes"]
    migrate -->|"exit code 0"| services["Update api, worker, reader and web"]
    migrate -->|"any other exit code, never started or still running"| stop["Release stops, services unchanged"]
    services --> rollout{"Within 15 minutes, the new revision is each service's only deployment, completed?"}
    rollout -->|yes| ready["Readiness on the site, then Released"]
    rollout -->|"rolled back, failed or still starting"| failed["Release fails, naming each service"]
    ready --> watched["Route 53 health check on /api/health/ready and the alarms keep watching"]
```

1. CI is green on the commit in `ankits1802/bodha-coder` (Continuous integration, above); then the same
   commit is pushed to `main` of `CHARTMATE-APP/bodha-coder`.
2. `deploy.yml` runs there only, from `main` only (a push or a run by hand), and only once the
   `AWS_DEPLOY_ROLE_ARN` repository variable exists (the `deploy` output of OpenTofu sets it with the cluster,
   repositories, task family prefix, subnets and security group). Its first step, `release.sh gate`, reads the
   check runs GitHub Actions reported for the commit in `ankits1802/bodha-coder` with the workflow's own token,
   and keeps those of the `ci.yml` run started by the push to `main`, never a pull request's.
   For every job of that commit's `ci.yml` the latest run must have completed with success; a job with no run,
   or one still running, cancelled, skipped or failed, stops the release before it takes any AWS credentials,
   and the log names each such job. A run still going on the same commit (the push run after a pull request's
   run, for one) stops it too: re-run the deploy once that run is green. Then the deploy assumes the role
   through GitHub OIDC, with no stored AWS keys; the role's trust requires the `production` environment and the
   ref `refs/heads/main`, so a run on another branch is refused.
3. It builds and pushes both images tagged with the commit SHA, unless ECR already holds them, so a
   re-run only releases. The web build takes `SITE_URL` from the repository variable.
4. It assumes the role again, so the release's waits end inside one one-hour session.
   `infra/deploy/release.sh release` copies each live task definition whole (OpenTofu owns the configuration,
   the release owns the image), leaves out the nine fields ECS sets itself (`taskDefinitionArn`, `revision`,
   `status`, `requiresAttributes`, `compatibilities`, `registeredAt`, `registeredBy`, `deregisteredAt`,
   `deleteRequestedAt`), sets the image and `APP_VERSION` of the container named after the family to the tag,
   and registers new revisions of `api`, `worker`, `reader`, `migrate`, `bootstrap` and `web`. Tags are not
   copied. The reader's task definition must exist first (OpenTofu creates it); without it the release stops
   here, before the migrations, and changes nothing.
5. It runs `migrate` as a one-off Fargate task in the task subnets with the worker's security group and reads
   it every 15 seconds until it stops, for up to 30 minutes. An exit code other than `0`, a task that never
   started, or a task still running after 30 minutes stops the release before a service changes; the log names
   the task, its exit code and the reason ECS gave. A migrate task the release stopped waiting for keeps
   running: re-run the deploy once it has stopped.
   The task first takes the Postgres advisory lock `migrations`; a migrate task started while another holds it
   stops at once, changing nothing, with "FAILED: another migration run holds the migration lock; this run
   changed nothing" and exit code 255. Each migration then runs and commits in a transaction of its own, so a
   failure leaves `alembic_version` at the last migration that committed, with that migration's changes in
   place, and the next release starts at the one that failed
   ([0143](decisions/0143-migration-lock-and-foreign-key-indexes.md)).
6. It updates `api`, `worker`, `reader` and `web` to the new revisions, leaving their task counts as they are (the
   reader's, 0 or more, is the autoscaler's), and names any service already moved if an update fails. Then it
   reads the four services every 15 seconds for up to 15 minutes. A service is released once the new revision
   is its only deployment, running as many tasks as it wants, with the rollout marked completed; a service at 0
   tasks is released once the new revision is its only deployment. The release fails as soon as a service's
   primary deployment runs another revision (the deployment circuit breaker rolled it back) or the new
   deployment is marked failed, and after 15 minutes if a service is still starting; the log gives each
   service's revision and task counts. The migrations have run by then, so a rolled-back service runs the
   release before on the new schema, which the rule below keeps safe; fix forward and release again. The
   worker and the reader stop their old task before starting the new one.
7. It asks `SITE_URL` + `/api/health/ready` (`https://www.bodhaai.co/api/health/ready`) for about three
   minutes and prints `Released <commit>` only once that answers `200`. The Route 53 health check alarms on its
   own when it fails.

Both release checks run against production read-only, with no change, before a deploy. With read access in a
shell (`AWS_PROFILE`, and `PYTHON=python` where `python3` is not installed),
`TAG=<commit> TASK_FAMILY_PREFIX=bodha-staging- ECR_API_REPOSITORY=<api repository URI>
ECR_WEB_REPOSITORY=<web repository URI> bash infra/deploy/release.sh plan <folder>` writes each live task
definition (`<family>.live.json`) beside the one the release would register (`<family>.json`) and registers
nothing. `aws ecs describe-services --cluster bodha-staging --services api worker reader web --output json`
saved to a file and `python infra/deploy/release.py rollout <file>` print how the release would judge the
services as they run now: `done`, then one line per service.

Old tasks keep serving while new ones start, so every migration must work with the code one
release back: add columns and tables first, remove them a release later. Roll back by redeploying
the previous task definition revisions; the schema is never downgraded automatically. Never roll the worker
back by releasing a commit from before [0111](decisions/0111-parallel-reading.md): `release.sh` would put
that code on today's task definition, with `AI_WORKERS=16`, and that code holds a connection through every
model call. Set `reader_max = 0` and apply first, which stops every reader, then redeploy the worker's earlier revision. The first HQ
account is created once with the same image and `python -m app.scripts.bootstrap_hq` as a one-off
task reading `bootstrap-hq`; further HQ owners are invited with `python -m app.scripts.invite_hq` or on
`/hq/team`. Migration 0010 gives `user_identities.realm` the default `practice` so the release before it
can still link practice accounts while both run; an HQ link from that release is refused until it ends.
Migration 0014 keeps `users.practice_id` and `users.role` for the release before it and mirrors that
release's user writes into `practice_memberships` with the `users_legacy_membership` trigger; the release
after it drops the trigger and both columns
([0037](decisions/0037-multi-practice-membership.md#rolling-deploy)).

### Releases that build indexes

A migration that builds an index `CONCURRENTLY` (0045, 0047, 0048, 0058, 0061) does it outside a transaction while
the services go on reading and writing. Each build reads its table twice. Before each read it waits for the
transactions writing to that table at that moment to end, and once for the older queries still running in the
database. So its time is its table's size plus the longest upload, read or job writing that table.

0061 builds 151 indexes on 75 tables, one after another. With no table past a million rows, the migrate task should
take one to three minutes, plus a few seconds for each build on a table being written at the time. On the
`db.t4g.micro` database, a table of several million rows adds roughly a minute for each index 0061 builds on it.
Check the largest tables before releasing it:

```
SELECT relname, n_live_tup, pg_size_pretty(pg_table_size(relid)) FROM pg_stat_user_tables
ORDER BY pg_table_size(relid) DESC LIMIT 10
```

Release at a quiet hour; the release waits up to 30 minutes for the migrate task
([0146](decisions/0146-releases-gated-on-ci-and-checked-after-rollout.md)). While it runs,
`SELECT relid::regclass, phase, blocks_done, blocks_total FROM pg_stat_progress_create_index` shows the build in
progress.

If the release's wait gives up while the task still runs, the release stops before any service changes and the task
carries on. Wait until it has stopped, then release again:

```
aws ecs describe-tasks --cluster bodha-staging --tasks <task arn> --query 'tasks[0].[lastStatus,containers[0].exitCode]'
```

The migrations it committed are not run again. A release started while it still runs stops at the migration lock,
changing nothing.

### Releases that stop reading

A migration that changes what the reading loops or the scheduled jobs touch runs with both reading services
stopped, at a quiet hour; notes uploaded meanwhile wait in the queue. Never apply OpenTofu while they are stopped:
apply sets the worker back to its count (`desired_counts`) and may resume the reader's scaling.

1. Stop the reader's scaling, then the worker and the reader (otherwise the waiting notes start a reader again):

   ```
   aws application-autoscaling register-scalable-target --service-namespace ecs \
     --scalable-dimension ecs:service:DesiredCount --resource-id service/bodha-staging/reader \
     --suspended-state DynamicScalingInSuspended=true,DynamicScalingOutSuspended=true,ScheduledScalingSuspended=true
   aws ecs update-service --cluster bodha-staging --service worker --desired-count 0
   aws ecs update-service --cluster bodha-staging --service reader --desired-count 0
   aws ecs wait services-stable --cluster bodha-staging --services worker reader
   ```

2. Release as usual. `release.sh` updates both services without touching their counts, so they stay at 0,
   and counts each as released once the new revision is its only deployment.
3. Start the worker and resume the reader's scaling; the reader starts once notes have waited two minutes:

   ```
   aws ecs update-service --cluster bodha-staging --service worker --desired-count 1
   aws ecs wait services-stable --cluster bodha-staging --services worker
   aws application-autoscaling register-scalable-target --service-namespace ecs \
     --scalable-dimension ecs:service:DesiredCount --resource-id service/bodha-staging/reader \
     --suspended-state DynamicScalingInSuspended=false,DynamicScalingOutSuspended=false,ScheduledScalingSuspended=false
   ```

Only the worker sends charts and mail, but the reader reads and records chart usage like the worker, so a
runbook that stops reading (Two plans and its follow-up, above) stops both.

### Backups and the restore drill

- RDS: automated backups (point in time) plus an AWS Backup plan that keeps a monthly snapshot for
  seven years in one vault with Vault Lock, in the production account and region. No copy goes to another
  account or region.
- S3: versioning, object lock and the lifecycle above. The bucket is not replicated.
- A second copy in a separate account and region is not set up. It needs a destination vault and key, a
  `copy_action` in `infra/tofu/modules/data/retention.tf` and SSE-KMS replication of the bucket.
- Every quarter, and after any change to the database setup, run a restore drill and record the
  result (restore time against the four-hour target, data loss against the five-minute target).
  The restored copy holds PHI, so it lives in an isolated recovery VPC in the production account,
  never in staging:
  1. Restore the production database to a point in time 15 minutes ago as a new instance.
  2. Run one `api` task in the recovery VPC with `DATABASE_URL` pointing at the restored instance as
     `bodha_runtime`
     and the production bucket (read access only).
  3. Check that `/api/health/ready` is ready, that row counts of `notes`, `analyses` and
     `access_log` match the source at that time, and that three random notes open with their PDFs.
  4. Delete the restored instance and the task, write the drill record, and fix whatever took
     longest.
