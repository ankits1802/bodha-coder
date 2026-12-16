# Bodha Assure

Clinical coding review. Bodha Assure reads each visit note, checks the billed codes against the
documentation, and sends the note to the right person: ready to approve, needs a coder, ask the
provider, or compliance. Approved claims are exported for billing as claim lines, or sent to the
practice's own clearinghouse as X12 837P files.

| Part | Stack |
|---|---|
| `frontend/` | Next.js (App Router), React, TypeScript, Tailwind CSS |
| `backend/` | Python, FastAPI, SQLAlchemy, Alembic, Postgres |
| AI | Gemini (Vertex AI for PHI, or the Developer API), one bundled structured call per note (E/M with modifiers and add-on codes, ICD-10-CM, CDI queries, audit risk, MIPS, risk adjustment) |
| Files | S3 or Cloudflare R2 (any S3-compatible store) |

Production runs on AWS at `https://www.bodhaai.co` (practices) and `https://admin.bodhaai.co` (Bodha HQ).

## Documentation

| Document | For |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | what each role sees and does, screen by screen |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | system context, data model, how a note flows, sign-in, billing, intake, records |
| [docs/CORE_API.md](docs/CORE_API.md) | the catalogue of shared backend components |
| [docs/DESIGN.md](docs/DESIGN.md) | the design system every screen follows |
| [docs/DEPLOY.md](docs/DEPLOY.md) | images, continuous integration, the AWS deployment and releases |
| [docs/DEPLOY-INTAKE.md](docs/DEPLOY-INTAKE.md) | how a practice drops files, emails notes or connects its EHR |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | runbooks |
| [docs/AI_GOVERNANCE.md](docs/AI_GOVERNANCE.md) | how the model is used, controlled and measured |
| [docs/TECH_DEBT.md](docs/TECH_DEBT.md) | known shortfalls and what clears them |
| [docs/decisions/](docs/decisions/README.md) | the decision log, with an index of which records still hold |
| [infra/tofu/README.md](infra/tofu/README.md), [infra/ses_intake/README.md](infra/ses_intake/README.md), [tools/load/README.md](tools/load/README.md) | the OpenTofu stacks, the email intake function, the load test |

## How a note moves

1. Anyone in the practice uploads PDF or Word (`.docx`) notes on Upload notes, or drops them on any
   page; a Word note is set into a PDF and its original kept ([0068](docs/decisions/0068-word-notes.md)). Page 1 of each file
   is read to propose the provider, date of service, place, patient and payer; the file name can carry
   them too (`2026-11-25 - REYES MARISOL - 99215 - Progress.pdf`). A practice can also drop PDFs in a
   watched folder, email them to its own intake address, or let Bodha pull signed notes from its EHR
   over FHIR.
2. The worker reads the PDF (text layer, or the PDF itself for scans), runs the review and stores
   the result as a new analysis revision with every suggestion, its reasoning and its evidence.
3. The note lands in a lane: ready to approve, needs a coder, ask the provider, or compliance. A coder
   accepts or keeps each suggestion, asks the provider, flags it for compliance, or approves it.
4. A provider gets one email a day listing every note waiting on them, opens the secure link, confirms a
   one-time code (or not, on a remembered device), answers every note in one sitting and signs once; each
   note gets its own signed addendum and is read again with it. A provider the practice invited signs in
   instead and answers from My notes; their email only asks them to sign in.
5. Approved notes appear in Ready to bill. A biller exports their claim lines as CSV or JSON, or sends
   them to the practice's clearinghouse as an 837P file over SFTP or downloads the file for its portal,
   and follows each claim to accepted or rejected from the clearinghouse's 999 and 277CA responses.

The diagrams of each step are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#how-a-note-flows).

## Run it

Backend (Python 3.14):

```
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.lock
.venv\Scripts\python.exe -m pip install --no-deps -e .
copy .env.example .env
alembic upgrade head
python -m app.scripts.bootstrap_hq
uvicorn app.main:app --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1
python -m app.worker
```

`backend/requirements.lock` pins every Python package, direct and transitive, for Linux images and
Windows alike; CI and the backend image install from it. After changing `pyproject.toml`, compile it
again from `backend` with uv 0.13.10 (installed in a separate environment):

```
uv pip compile pyproject.toml --extra dev --universal --python-version 3.14 --no-header --no-annotate -o requirements.lock
```

Add `--upgrade` to move every pin to its latest release. CI fails when the lock and `pyproject.toml`
disagree.

Frontend (Node 24):

```
cd frontend
npm ci
npm run dev
```

The frontend proxies `/api` to `BACKEND_URL` (default `http://localhost:8000`), and its server reads the
plan catalog from there to render `/` and `/pricing`. Run uvicorn with
`--proxy-headers` and `--forwarded-allow-ips` set to the web server's address so the access log
records the visitor's address, not the proxy's.

### API types

Every JSON route declares a response model (`backend/app/api/responses/`), and the frontend's API
types are generated from the OpenAPI document. After changing a route, a response model or a request
body, regenerate both files from the repository root and commit them:

```
backend\.venv\Scripts\python.exe tools\export_openapi.py
cd frontend
npm run api:types
```

The first writes `frontend/openapi.json` (no database or secrets needed), the second
`frontend/src/lib/api/schema.ts`. Screens import the named types in `frontend/src/lib/api/types.ts`,
which alias the generated schemas. CI regenerates both and fails when either differs.

## Configuration

All settings are environment variables read by `backend/app/core/config.py`; `.env.example` lists
them. For Cloudflare R2 set `S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com`,
`S3_REGION=auto` and `S3_SERVER_SIDE_ENCRYPTION=` (R2 encrypts at rest itself).

### Email and text messages

| Setting | Values |
|---|---|
| `EMAIL_TRANSPORT` | `ses` (Amazon SES API), `smtp` (any SMTP server over STARTTLS, including the SES SMTP endpoint), `outbox` (writes each message to `MAIL_OUTBOX_DIR`, for local runs) |
| `SMS_TRANSPORT` | `sns` (Amazon SNS), `twilio`, `outbox` |
| `SNS_ORIGINATION_NUMBER` | the toll-free or 10DLC number registered in AWS End User Messaging SMS that SNS texts come from; texts are offered only once it is set (or, for Twilio, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM`), and always in development |
| `MAIL_FROM` | a sender on a domain verified in SES, for example `Bodha Assure <no-reply@yourpractice.com>` |
| `AWS_MESSAGING_REGION` | the SES and SNS region, for example `us-east-1` |
| `SES_CONFIGURATION_SET` | optional, to track bounces and complaints |

SES and SNS use the standard AWS credential chain: an IAM role on the server, or `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY`. The role needs `ses:SendEmail` and, for texts, `sns:Publish`. Move the SES
account out of the sandbox and verify the sending domain (SPF, DKIM, DMARC) before inviting real users.
Every email is sent as plain text with an HTML version; no message contains patient details.

### Clearinghouse claims

What a practice fills in before its first 837P file (practice details, payer ids, charges, provider
NPIs and the clearinghouse connection) is in the [user guide](docs/USER_GUIDE.md#settings-setup); what each claim
still needs is listed by `services.claim_readiness` ([ARCHITECTURE.md](docs/ARCHITECTURE.md#clearinghouse-claims-837p),
[0051](docs/decisions/0051-clearinghouse-837p.md)).

| Setting | Values |
|---|---|
| `CLEARINGHOUSE_ENCRYPTION_KEY` | a Fernet key, made like `MFA_ENCRYPTION_KEY` but separate, that seals each practice's clearinghouse password or private key; needed by the API and the worker for SFTP connections, not for portal downloads. A comma-separated list rotates keys (see `docs/OPERATIONS.md`); losing it means each practice enters its password or key again |
| `CLEARINGHOUSE_TIMEOUT_SECONDS` | seconds to wait for a clearinghouse's SFTP server (30) |

### Sign-in and two-step verification

| Setting | Values |
|---|---|
| `MFA_ENCRYPTION_KEY` | a Fernet key that encrypts every two-step secret at rest; required once anyone sets up two-step verification. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep it with the other secrets: losing it means everyone sets up two-step again. A comma-separated list rotates keys without an outage (see `docs/OPERATIONS.md`) |
| `ADMIN_URL` | the HQ console's own host, for example `https://admin.bodhaai.co`; empty keeps HQ on `APP_URL`. With it set, HQ accounts sign in only there and practice accounts only on `APP_URL`, so one email can hold both; locally use `http://admin.localhost:3000`, and give the web server the same `ADMIN_URL` and `SITE_URL`. More HQ owners are invited on `/hq/team` or with `python -m app.scripts.invite_hq "Full Name <email>"` ([0033](docs/decisions/0033-hq-on-its-own-host.md)) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | an OAuth 2.0 client of type "Web application" in Google Cloud. Sign in with Google stays off until both are set |
| `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT` | an Entra ID app registration (tenant `common` by default). Sign in with Microsoft stays off until the id and secret are set |
| `YAHOO_CLIENT_ID`, `YAHOO_CLIENT_SECRET` | a Yahoo app with OpenID Connect. Sign in with Yahoo stays off until both are set |
| `SELF_SIGNUP_ENABLED`, `TRIAL_DAYS`, `TRIAL_SEATS` | self sign-up on or off (on by default), and the length (14 days) and seats (5) of a new trial |
| `TERMS_URL`, `BAA_URL`, `PRIVACY_URL`, `AGREEMENT_VERSION` | the documents a new practice agrees to and the version stored with its acceptance. Production refuses to start self sign-up without the terms and the BAA |
| `SIGNING_KEY_ID` | the AWS KMS key (ARN of an `ECC_NIST_P256` sign and verify key) that seals every signed approval, compliance decision, provider statement and sign-up agreement. Production refuses to start without it; elsewhere an unset key seals with a fixed development key that production never accepts. Anyone can check a seal at `/verify` ([0040](docs/decisions/0040-e-signatures-and-sealed-records.md)) |

Register `{APP_URL}/api/auth/{provider}/callback` (for example
`https://www.bodhaai.co/api/auth/microsoft/callback`) as each service's redirect URI, and
`{ADMIN_URL}/api/auth/{provider}/callback` as well when `ADMIN_URL` is set; requests reach
the API through the web server's `/api` proxy. The addresses for every environment are in
[docs/DEPLOY.md](docs/DEPLOY.md#self-sign-up-and-sign-in-services).

Sign-in, sign-up, password reset, two-step codes, service returns, provider codes and demo requests are
rate limited per address and account, so uvicorn must see the visitor's address (`--proxy-headers` and
`--forwarded-allow-ips`, above). A session lasts up to 7 days without use and 30 days in all; a practice
may choose a shorter inactivity sign-out, down to 15 minutes ([0063](docs/decisions/0063-longer-sign-in.md)). How each feature behind these settings works is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#security):

| Feature | Where it is described |
|---|---|
| Self sign-up at `/sign-up`, with a work email or a sign-in service | [Self sign-up](docs/ARCHITECTURE.md#security), [0026](docs/decisions/0026-self-serve-sign-up.md) |
| One person in several practices, with a role in each | [Memberships](docs/ARCHITECTURE.md#security), [0037](docs/decisions/0037-multi-practice-membership.md) |
| Organizations, combined billing and joining by email domain | [Organizations and email domains](docs/ARCHITECTURE.md#organizations-and-email-domains), [0044](docs/decisions/0044-organizations-and-domain-join.md) |
| SAML 2.0 single sign-on for verified domains | [Single sign-on](docs/ARCHITECTURE.md#security), [OPERATIONS.md](docs/OPERATIONS.md#single-sign-on-set-up-and-recover), [0061](docs/decisions/0061-saml-single-sign-on.md) |
| Google Drive connected once per person and practice, with folders | [Google Drive](docs/ARCHITECTURE.md#intake), [OPERATIONS.md](docs/OPERATIONS.md#google-drive-set-up-the-picker), [0132](docs/decisions/0132-lasting-drive-connection-and-folders.md) |
| Practice-defined quality measures and usage timing | [Quality measures and usage timing](docs/ARCHITECTURE.md#quality-measures-and-usage-timing), [0045](docs/decisions/0045-practice-measures-and-usage-timing.md) |

### EHR connection

| Setting | Values |
|---|---|
| `EHR_KEY_ENCRYPTION_KEY` | Fernet keys (comma-separated to rotate) that encrypt each practice's EHR private key at rest, on the API and the worker; empty keeps the EHR connection unavailable. Generate one the same way as `MFA_ENCRYPTION_KEY`, never the same key |

How Bodha pulls signed notes over FHIR: [ARCHITECTURE.md](docs/ARCHITECTURE.md#ehr-over-fhir); how a
practice and its EHR vendor connect: [DEPLOY-INTAKE.md](docs/DEPLOY-INTAKE.md#option-4-pull-signed-notes-from-the-practices-ehr-over-fhir)
([0060](docs/decisions/0060-ehr-connection-over-fhir.md)).

### Email intake

| Setting | Values |
|---|---|
| `EMAIL_INTAKE_DOMAIN` | the intake host, for example `intake.bodhaai.co`, on the API and the worker; empty keeps email intake unavailable |
| `EMAIL_INTAKE_BUCKET` | the bucket SES writes raw mail into; empty reads `ses-inbound/` in `S3_BUCKET` |

How it works: [ARCHITECTURE.md](docs/ARCHITECTURE.md#email), [infra/ses_intake](infra/ses_intake/README.md),
[0046](docs/decisions/0046-email-intake.md).

### Plans and billing

| Setting | Values |
|---|---|
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | card payments per chart through Stripe Checkout, meter events and the Billing Portal; offered once the key and the webhook secret are set (prices are found by lookup key) |
| `BILLING_GRACE_DAYS` | days of access after a failed payment (7) |

Admins subscribe to Complete on `/settings/plan` (Settings, Plan), and HQ arranges Enterprise rates; rates live in
`backend/app/models/service_tiers.py`, tiers in `backend/app/services/service_tiers.py` and limits in
`backend/app/services/plans.py`, and only verified webhooks change a subscription. Setting up the meters, prices, portal and
webhooks: [docs/DEPLOY.md](docs/DEPLOY.md#set-up-stripe).

### Gemini on Vertex AI

Clinical notes are PHI. Send them to Gemini through Vertex AI, which Google's HIPAA BAA covers; the
Gemini Developer API (`GEMINI_API_KEY`) is for development with made-up notes.

| Setting | Values |
|---|---|
| `GEMINI_BACKEND` | `developer` (default, uses `GEMINI_API_KEY`), `vertex`, or `demo` (canned reviews of synthetic notes, no model call; refused when `APP_ENVIRONMENT` is `production`) |
| `APP_ENVIRONMENT` | `production` (default), `staging` or `development` |
| `GOOGLE_CLOUD_PROJECT` | the Google Cloud project that holds the signed BAA and has the Vertex AI API enabled |
| `GOOGLE_CLOUD_LOCATION` | a regional endpoint such as `us-central1`, where notes are processed |
| `GEMINI_MODEL` | a Gemini model Vertex serves in that location |
| `GEMINI_INPUT_TOKENS`, `GEMINI_PDF_PAGES` | that model's input window (default 1048576) and the pages of one PDF it reads (default 1000); a note over either fails as "Too long to read" before it is sent ([0114](docs/decisions/0114-note-size-assignment-and-cost-alert.md)) |
| `MODEL_PRICES` | a JSON object from model name to `{"input": …, "output": …}` in USD per million tokens, used to keep what each review cost and shown on HQ's Spend page; defaults to `gemini-3.8-flash` at 0.50 and 3.00, an estimate to set from Google's price list ([0035](docs/decisions/0035-model-spend-per-provider.md)) |
| `GEMINI_TEMPERATURE`, `GEMINI_SEED`, `GEMINI_THINKING_BUDGET`, `GEMINI_MAX_OUTPUT_TOKENS` | the generation settings of every call: 0, 20261213, 8192 thinking tokens and 65536 output tokens by default, kept with each run ([0117](docs/decisions/0117-engine-fixes-after-review.md)) |
| `AI_QUOTA_REFUSALS`, `AI_QUOTA_HOURS` | a read the model's quota refuses is put back without spending an attempt until it has been refused 12 times or for 24 hours, then it fails ([0117](docs/decisions/0117-engine-fixes-after-review.md)) |
| `AI_WORKERS`, `WORKER_ROLE` | notes one worker process reads at once (default 8), and `all` (default: reads and the scheduled jobs) or `reader` (reads only) ([0111](docs/decisions/0111-parallel-reading.md)) |
| `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT_SECONDS` | the database connections one process may hold (default 5 and 10) and how long it waits for one (30 seconds); the worker refuses to start with fewer than `AI_WORKERS`, plus 7 when `WORKER_ROLE` is `all` |

Vertex uses Application Default Credentials: the service account attached to the worker on Google
Cloud, workload identity federation elsewhere, or `GOOGLE_APPLICATION_CREDENTIALS` pointing at a key
file kept outside the repository. Grant the account the Vertex AI User role. Never put credentials
in `.env` values that are committed. PDFs are sent inline (up to 50 MiB); a larger one fails with
"PDF too large for Vertex inline; split it". See
[docs/decisions/0012-vertex-ai.md](docs/decisions/0012-vertex-ai.md).

## Deploy

`backend/Dockerfile` builds one image for the API, the worker and migrations; `frontend/Dockerfile`
builds the web image, which takes `BACKEND_URL` at start. CI builds both on every push. For a local
or staging stack with Postgres and LocalStack:

```
copy .env.compose.example .env.compose
docker compose --env-file .env.compose up --build
```

Production is provisioned with OpenTofu (`infra/tofu`): CloudFront in front of an internal load
balancer, ECS on Fargate for the API, the worker, a reader and the web server, RDS, S3 with Object Lock, SES,
KMS, Secrets Manager and CloudWatch ([docs/DEPLOY.md](docs/DEPLOY.md#what-opentofu-builds-today)). A
commit is released by `deploy.yml` from the private origin once CI passed on the public repository
([docs/DEPLOY.md](docs/DEPLOY.md#releases-migrations-first)). Runbooks are in
[docs/OPERATIONS.md](docs/OPERATIONS.md), the load test in [tools/load/README.md](tools/load/README.md),
and the synthetic gold set for measured accuracy (`tools/gold_set/`) is loaded and reported as
[the operations runbook](docs/OPERATIONS.md#load-the-synthetic-gold-set-and-report-its-accuracy) describes.

## Checks

Every test, type check and build runs on GitHub Actions (`.github/workflows/ci.yml`), never locally: the
hygiene check, the Python lock against `pyproject.toml`, ruff, the OpenAPI document and the generated
frontend types against the code, the migrations up and down against Postgres, pytest, the frontend lint,
type check, tests and build, the images, the OpenTofu stacks, the browser journeys of each role and the
WCAG 2.2 AA sweep of every screen in light, dark and Larger text. A nightly workflow signs in to
production read-only as two canary accounts. The jobs: [docs/DEPLOY.md](docs/DEPLOY.md#continuous-integration);
the journeys, the sweep and the canary: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#browser-journeys-and-the-production-canary)
([0050](docs/decisions/0050-browser-journeys-and-production-canary.md),
[0062](docs/decisions/0062-accessibility-sweep-of-every-screen.md)).

## Data sources

| Data | Source | Retrieved |
|---|---|---|
| CMS-HCC V28 ICD-10 mapping, relative factors (community non-dual aged and disabled, institutional), hierarchies, interactions (`backend/app/codes/data/hcc_v28_2027*`) | CMS PY 2027 initial model software, [py-2027-initial-model-software.zip](https://www.cms.gov/files/zip/py-2027-initial-model-software.zip) (package `CMS_HCC_v28_2027_T1_initial_package_v2`); rebuilt with `tools/vendor_hcc.py`; SHA-256 values in `hcc_v28_2027.meta.json` | 2026-11-26 |
| CMS CY 2023 to CY 2027 physician fee schedule RVUs, global days and conversion factors for Medicare national estimates (`backend/app/codes/data/pfs_rvu_2023*` to `pfs_rvu_2027*`) | CMS PFS Relative Value Files, [RVU23D](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu23d) (October 2023 release, [rvu23d.zip](https://www.cms.gov/files/zip/rvu23d.zip), `PPRRVU23_OCT.csv`, one conversion factor 33.8872), [RVU24D](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu24d) (October 2024 release, [rvu24d.zip](https://www.cms.gov/files/zip/rvu24d.zip), `PPRRVU24_OCT.csv`, conversion factor 33.2875 from 2024-03-09) with [RVU24A](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu24a) (January 2024 release, [rvu24a-updated-04/01/2024.zip](https://www.cms.gov/files/zip/rvu24a-updated-04/01/2024.zip), `PPRRVU24_JAN.csv`, conversion factor 32.7442 for 2024-01-01 to 2024-03-08; the tool checks that RVU24D prices each of its 7,320 payable codes alike), [RVU25D](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu25d-0) (October 2025 release, [rvu25d-updated-09/11/2025.zip](https://www.cms.gov/files/zip/rvu25d-updated-09/11/2025.zip), `PPRRVU2025_Oct.csv`, one conversion factor 32.3465), [RVU26D](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu26d) (October 2026 release, [rvu26d-updated-08-26-2026.zip](https://www.cms.gov/files/zip/rvu26d-updated-08-26-2026.zip), `PPRRVU2026_Oct_nonQPP.csv`, conversion factor 33.4009) and [RVU27A](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu27a) (January 2027 release, [rvu27a-updated-11-24-2026.zip](https://www.cms.gov/files/zip/rvu27a-updated-11-24-2026.zip), `PPRRVU2027_Jan.csv`, conversion factor 32.6286), rows with a blank modifier; rebuilt with `tools/vendor_pfs_rvu.py`; SHA-256 values in the manifests | 2026-11-27 (2026), 2026-12-04 (2027), 2026-12-13 (2023, 2024, 2025) |
| CMS CY 2025 E/M visit services by specialty for the E/M level mix (`backend/app/codes/data/em_specialty_2025*`) | CMS Medicare Part B, [Evaluation and Management (E/M) Codes by Specialty reports](https://www.cms.gov/data-research/statistics-trends-reports/medicare-fee-service-parts-b/medicare-utilization-part-b/evaluation-management-em-codes-specialty-reports) (page modified 2026-08-28), [cy-2025-evaluation-management-em-codes-specialty.xlsx](https://www.cms.gov/files/document/cy-2025-evaluation-management-em-codes-specialty.xlsx-1), allowed services of the office, nursing facility, home and inpatient families (CMS leaves out rows under 11 services); rebuilt with `tools/vendor_em_specialty.py`; SHA-256 values in `em_specialty_2025.meta.json` | 2026-11-27 |
| Medicare NCCI practitioner procedure-to-procedure edits, 2027 Q1 (`backend/app/codes/data/ncci_ptp_2027q1.tsv.gz`) | CMS [Medicare NCCI PTP edits](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-procedure-procedure-ptp-edits), version v330r0 effective 2027-01-01, the four parts `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f1.zip` to `-f4.zip` combined (2,641,856 edits; 1,753,961 kept: indicator 0 or 1 and in effect on or after 2025-10-01); rebuilt with `tools/fetch_ncci.py`; SHA-256 values in `ncci_practitioner.meta.json` | 2026-12-04 |
| Medicare NCCI add-on code edits, 2027 Q1 (`backend/app/codes/data/ncci_aoc_2027q1.tsv.gz`) | CMS [Medicare NCCI add-on code edits](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-add-code-edits), [medicare-ncci-q1-add-code-edits-120126.zip](https://www.cms.gov/files/zip/medicare-ncci-q1-add-code-edits-120126.zip) (`AOC_V2027Q1-F-MCR.txt`); same manifest | 2026-12-04 |
| Medicare NCCI practitioner services MUE tables, 2025 Q4 to 2027 Q1 (`backend/app/codes/data/ncci_mue_*.tsv.gz`) | CMS [Medicare NCCI MUEs](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-medically-unlikely-edits-mues) and the [MUE archive](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-medically-unlikely-edit-mue-archive), `medicare-ncci-<year>-q<n>-practitioner-services-mue-table.zip` through 2026 Q4 and `medicare-ncci-q1-2027-practitioner-services-mue-table.zip`: code, MUE value, adjudication indicator; same manifest | 2026-12-04 |
| ICD-10-CM code descriptions in tabular order, FY 2023 (the October 2022 release and the April 1, 2023 update), FY 2024 and FY 2025, valid for dates of service 2022-10-01 to 2025-09-30 (`backend/app/codes/data/icd10cm_2023*`, `icd10cm_2023-04*`, `icd10cm_2024*`, `icd10cm_2025*`; FY 2026 and 2027 came from ChartMate, below) | FY 2023 to 2023-03-31: CDC NCHS [icd10-Order-CodeFiles2023.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2023/icd10-Order-CodeFiles2023.zip) (`icd10cm-order-2023.txt`, the October 2022 release; the CMS page posts only the April version); FY 2023 from 2023-04-01: CMS [ICD-10](https://www.cms.gov/medicare/coding-billing/icd-10-codes), [2023-code-descriptions-tabular-order-updated-01/11/2023.zip](https://www.cms.gov/files/zip/2023-code-descriptions-tabular-order-updated-01/11/2023.zip) (`icd10cm_order_2023.txt`, the same bytes as the CDC April 1, 2023 order file); FY 2024: CMS [2024-code-descriptions-tabular-order-updated-02/01/2024.zip](https://www.cms.gov/files/zip/2024-code-descriptions-tabular-order-updated-02/01/2024.zip) (`icd10cm_order_2024.txt`, the same bytes as the CDC October 2023 and April 2024 order files); FY 2025: CMS [2025-code-descriptions-tabular-order.zip](https://www.cms.gov/files/zip/2025-code-descriptions-tabular-order.zip) (`icd10cm_order_2025.txt`, the same bytes as in the April 2025 update); rebuilt with `tools/vendor_icd.py`, which reproduces the 2026 artefact's content from the CDC order file; SHA-256 values in the manifests | 2026-12-13 |
| ICD-10-CM manifestation codes and Excludes1 notes (`backend/app/codes/data/icd10cm_conventions_*`) | CDC NCHS ICD-10-CM tabular XML, FY 2023 October 2022 release ([icd10cm-Tabular-Index-2023.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2023/icd10cm-Tabular-Index-2023.zip)); CMS ICD-10-CM tabular XML, FY 2023 April 1 update ([2023-code-tables-tabular-and-index-updated-01/11/2023.zip](https://www.cms.gov/files/zip/2023-code-tables-tabular-and-index-updated-01/11/2023.zip)), FY 2024 ([2024-code-tables-tabular-and-index-updated-02/01/2024.zip](https://www.cms.gov/files/zip/2024-code-tables-tabular-and-index-updated-02/01/2024.zip), the April 2024 tabular), FY 2025 ([2025-code-tables-tabular-and-index.zip](https://www.cms.gov/files/zip/2025-code-tables-tabular-and-index.zip)), CDC NCHS ICD-10-CM tabular XML, FY 2026 ([icd10cm-table and index-2026.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2026/icd10cm-table%20and%20index-2026.zip)) and FY 2027 ([icd10cm-table-and-index-2027.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2027/icd10cm-table-and-index-2027.zip)); rebuilt with `tools/vendor_icd_conventions.py`; SHA-256 values in the manifests | 2026-12-04, 2026-12-13 (FY 2023, 2024, 2025) |

## Reused from ChartMate

ICD-10-CM releases FY 2026 and 2027 (CDC, public domain; FY 2023 to 2025 are vendored from CDC and CMS, above), the CMS 2026 physician fee schedule code list (codes
only), the CMS MIPS 2026 catalog and reporting-code table, the practice MIPS list rules, and the
CDI gap, audit checklist, E/M and MIPS review prompts. See
[docs/decisions/0002-reuse-chartmate.md](docs/decisions/0002-reuse-chartmate.md).
