# Architecture

## System context

Production as OpenTofu builds it (`infra/tofu/envs/production`, us-east-1). How it is provisioned and
released: [DEPLOY.md](DEPLOY.md); where it differs from the reference design: [What OpenTofu builds
today](DEPLOY.md#what-opentofu-builds-today).

```mermaid
flowchart LR
    people["Browser: practice staff, HQ, providers on the secure link"]
    mailers["Practice scanners and mailboxes"]
    subgraph aws["AWS account, us-east-1"]
        cdn["CloudFront: www and admin hosts"]
        alb["Internal load balancer"]
        web["web: Next.js on ECS Fargate"]
        api["api: FastAPI on ECS Fargate"]
        worker["worker: python -m app.worker on ECS Fargate"]
        rds[("RDS PostgreSQL 17")]
        docs[("S3 documents bucket, Object Lock")]
        inbound[("S3 inbound mail bucket")]
        ses["SES: sending and receiving"]
        lambda["Lambda: email intake function"]
        kms["KMS: data key and signing key"]
        secrets["Secrets Manager"]
    end
    gemini["Gemini"]
    payments["Stripe"]
    sftp["Practice clearinghouse: SFTP"]
    ehr["Practice EHR: FHIR"]

    people -->|HTTPS| cdn
    cdn -->|VPC origin| alb
    alb -->|"/api/*"| api
    alb -->|every other path| web
    web -->|"/api proxy, plan catalog"| alb
    api -->|SQL| rds
    worker -->|"SQL, job queue"| rds
    api -->|"PDFs, exports, 837P files"| docs
    worker -->|"raw replies, intake, sweeps"| docs
    mailers -->|SMTP over TLS| ses
    ses -->|raw message| inbound
    ses -->|invokes| lambda
    lambda -->|envelope JSON| inbound
    worker -->|"reads, keeps, deletes"| inbound
    api -->|email| ses
    worker -->|"reminders, digests"| ses
    api -->|seals signed records| kms
    secrets -->|read at task start| api
    secrets -->|read at task start| worker
    worker -->|review of each note| gemini
    api -->|signature check| gemini
    api -->|"checkout and portal, webhooks back"| payments
    worker -->|provider count sync| payments
    api -->|"host key, test, send"| sftp
    worker -->|response files| sftp
    api -->|"save, test"| ehr
    worker -->|pulls signed notes| ehr
```

Texts go through SNS once a toll-free number is registered ([DEPLOY.md](DEPLOY.md#text-messages-sns)).
Tasks reach the internet from public subnets; SFTP and FHIR requests go only to public addresses
([0051](decisions/0051-clearinghouse-837p.md), [0060](decisions/0060-ehr-connection-over-fhir.md)).

## Processes

| Process | Command | Does |
|---|---|---|
| API | `uvicorn app.main:app` | authentication, tenants, uploads, review actions, provider links, exports |
| Worker | `python -m app.worker` | claims queued analyses (`FOR UPDATE SKIP LOCKED`, the practice with the fewest reads running first), runs the review, stores results |
| Web | `next start` | the web client; proxies `/api` to the API; with `ADMIN_URL` set, keeps `/hq` on the admin host and practice pages on the main host (`src/proxy.ts`) |

Both Python processes share Postgres and the object store. The worker runs `AI_WORKERS` loops, a
recovery loop that re-queues analyses left running by a stopped worker, and a reminder loop every five
minutes: provider requests past their deadline become `expired` (the note returns to its lane, a held claim
is released and the asker is told), and from 09:00 in each practice's time zone each provider with open
requests gets one email for that practice: the requests batched since the last one and a reminder for those
emailed before that day (Provider requests, below). Every five minutes it also draws, between 07:00 and 08:00
practice time, the day's review round of each sampled group (Sampled approval, below). Once a day it deletes stored files that no record holds (the orphan sweep, below)
and removes access-log entries past their retention, never younger than 2557 days (Records, below), and the
copied-text passages of notes seen more than 180 days ago or voided ([0083](decisions/0083-copied-text-across-notes.md)).
Every five minutes it sends the charts read by paying practices to Stripe as meter events, and every hour
it charges the saved PayPal accounts whose month has ended (Plans and billing, below), and every hour it tells the admins of a practice whose plan ends within
three days (Inbox, below). Every minute it reads the watched folders and the email that arrived for
intake, and pulls signed notes from each connected EHR at most every 15 minutes (Intake, below). Every ten minutes it reads the response folder of each practice that sends claims
to its clearinghouse over SFTP (Clearinghouse claims, below). Every 30 seconds it reads the pages without text of
read notes whose current PDF has not been read yet (Scanned pages, below).

With `SENTRY_DSN` (api, worker) or `WEB_SENTRY_DSN` (web) set, errors also go to Sentry, scrubbed to
exception types and stack frames; without them no SDK is started
([0047](decisions/0047-error-tracking-off-until-configured.md)).

## API types

Request bodies are pydantic models (`api/bodies.py`, `api/quality_bodies.py`). Services build each
response as a dictionary; the route declares its pydantic response model with `response_model=`,
from `api/responses/<area>.py`. The types flow one way:

| Step | Where | Rule |
|---|---|---|
| Route | `api/routes/<area>.py` | every JSON route names a response model. File downloads (claims CSV, defense packet PDF, addendum text) declare their media type with `responses.base.file_download`; the Google redirects declare `RedirectResponse`; 204 routes have no body |
| Validation | `responses.base.View` | `extra="forbid"`: a key the service builds but the model does not declare fails the request (500) and the test that reaches it, so the model and the service cannot drift silently |
| Errors | `responses.errors` | every non-2xx JSON body is `{"error", "message"}` (`ErrorResponse`, codes in `core.errors.ERROR_CODES`). Each operation documents `422` (takes input), `401` (needs a session), `403` (role guard) and `default`, read from its dependency tree; unknown routes, wrong methods and unhandled exceptions answer in the same shape, the last with a fixed message |
| Exact keys | `responses.base.ExactRoute` | every router uses it; it serialises with `exclude_unset`, so a response carries exactly the keys the service built. A key a service may leave out is declared `Omittable[...] = None` (optional in the schema, never `null`) |
| Document | `tools/export_openapi.py` | writes `frontend/openapi.json` (sorted keys, LF) from `app.main.app.openapi()` with placeholder settings, no database |
| Frontend | `npm run api:types` | `scripts/api-types.mjs` runs openapi-typescript on `openapi.json` and prints `src/lib/api/schema.ts` without comments |
| Screens | `src/lib/api/types.ts` | named aliases over `components["schemas"]` (`NoteDetail`, `QueueRow`, …) and the literal unions derived from them (`NoteStatus = NoteSummary["status"]`). Hand-written there: query and form types the client composes (`QueueQuery`, `UploadPlan`, `InviteBody`, …) and `MdmElements`, the reading of a finding's free-form `detail` |

CI regenerates both files (backend job: `openapi.json`; frontend job: `schema.ts`) and fails on any
difference. Decision: [0022](decisions/0022-typed-responses.md).

## Data model and revisions

Nothing a person or the model produced is overwritten or deleted while it must be kept: seven years
(2557 days) from creation, and seven years after a practice closes. Postgres enforces it with
triggers, database timestamps, hash chains and a least-privilege runtime role (Records, below).

The main tables of a note's life, by foreign key (accounts and organizations are in
[Organizations and email domains](#organizations-and-email-domains)):

```mermaid
erDiagram
    practices ||--o{ providers : employs
    practices ||--o{ batches : receives
    providers ||--o{ batches : "files under"
    batches ||--o{ notes : holds
    providers ||--o{ notes : "wrote"
    notes ||--o{ note_texts : "document and addendum revisions"
    notes ||--o{ analyses : "model runs"
    analyses ||--o{ suggestions : proposes
    notes ||--o{ decisions : "choices on suggestions"
    notes ||--o{ code_sets : "billed and final revisions"
    notes ||--o{ note_changes : "in-place changes"
    notes ||--o{ note_returns : "returns by compliance"
    notes ||--o{ addendum_requests : "questions to the provider"
    addendum_requests ||--o| note_texts : "signed addendum"
    notes ||--o{ approved_claims : "claim frozen at each approval"
    claim_exports ||--|{ claim_export_items : contains
    approved_claims ||--o{ claim_export_items : "exported as"
    claim_submissions ||--|{ claim_submission_items : contains
    approved_claims ||--o{ claim_submission_items : "sent as"
    claim_submissions ||--o{ claim_acks : "answered by"
    practices ||--o{ access_log : "every PHI read, change and export"
    notes ||--o| passage_notes : "indexed text"
    notes ||--o{ ocr_runs : "scanned pages read, one per PDF"
    passage_notes ||--o{ passages : "fingerprinted passages"
    passage_clusters ||--o{ passages : "recurring text"
```

| Table | Holds | Revisions |
|---|---|---|
| `notes` | one visit document: file, patient, date of service, provider, place, lane, headline, `impact_cents` (the estimated dollar change of the derived claim, set at each placement), `returned_at` (set while a compliance return is open, cleared by approval or a new flag); a voided note keeps `status_before_void`, `voided_at`, `voided_by` and `void_reason` | current state only; everything below is the history; never deleted |
| `note_changes` | each in-place change of a note with old and new value, reason, who and when: `status` (void, restore), `flag`, `payer`, `assignee`, `visit_type` | append-only |
| `note_returns` | each return of a note by compliance: the structured reason (`level_not_supported`, `documentation_missing`, `coding_error`, `ask_provider`, `payer_policy`, `other`), the optional note (required for Other, at most 500 characters), the flag it cleared, who and in which role, the current analysis and the finding keys that need a fresh decision ([0043](decisions/0043-one-findings-list-and-returns.md)) | append-only; the database refuses updates, deletes and truncation (migration 0018) |
| `note_texts` | the note's text: a `document` revision for each PDF (extracted text, or empty for a scan until the model's text is stored as the next `document` revision), then one per signed addendum. A read uses the texts from the latest `document` revision onward | append-only |
| `ocr_runs` | one per note and PDF SHA-256: whether its pages without text were `read` (words stored at `words_key`), `not_needed` or `refused`, the `engine` (`textract`, `fake`), `pages_read` and `pages_skipped` ([0096](decisions/0096-highlights-on-scanned-pdfs.md)) | append-only (stamped by Postgres, refused updates, deletes and truncation; migration 0039); a replaced PDF gets its own row; removed only with the practice by `bodha_purge_practice` |
| `analyses` | one row per model run or re-derivation: inputs (context, with the billed codes' modifiers and units), model, prompt version, tokens (top-up calls included), `cost_microusd` and the `price_snapshot` it was priced at, validated report, raw response key, rendered prompt key and its SHA-256, `app_version`, `generation` (per call: model, schema SHA-256, temperature, schema applied), `document_key` | outcome and cost columns written once; older runs become `superseded`; never deleted |
| `analysis_failures` | each failed attempt of an analysis: attempt, error, whether it was retried | append-only |
| `passage_notes` | one per note whose `document` text is indexed for copied text and repeat visits ([0091](decisions/0091-repeat-visit-windows.md)): practice, provider, note, keyed patient key, date of service, the text revision read ([0083](decisions/0083-copied-text-across-notes.md)) | derived; rebuilt when the document text changes, removed 180 days after the date of service or when the note is voided |
| `passages` | each passage of 20 or more words in the history, review of systems, exam or assessment and plan, and each total-time statement: section, offsets into the text revision, word count, keyed exact hash, SimHash and its four salted band keys (GIN index), cluster; never the text | derived; deleted with their `passage_notes` row |
| `passage_clusters` | each passage that recurs in a practice: first note, first seen, `template` (three providers use it), `flagged_at` (a note first crossed a threshold with it), `approved_by` and `approved_at` (compliance approved it as a template) | derived; current state; removed when no passage is left |
| `suggestions` | each suggestion of an analysis: kind, codes before and after, action, reasoning, evidence quotes, severity, detail | belong to one analysis |
| `decisions` | each choice a person made on a suggestion, and each diagnosis-pointer choice for a claim line (`pointers:<code>:<diagnoses>`), with the person's role and, for a choice that departs from Bodha or a hand-linked pointer, `override_reason` and `override_note` | append-only; the latest per key applies; a reason given later is a new row |
| `code_sets` | billed and final code lists; a final procedure line carries its `pointers` when the coder linked them; a hand edit of billed codes carries its role, `override_reason` and `override_note` | append-only revisions per kind |
| `addendum_requests` | questions sent to a provider (each with its `topic` label, an optional `section` and quotes), the answers, the signed addendum and the text built from the answers before any edit (`built_text`); `purpose` `questions` or `level_change` (with `approved_claim_id`, the snapshot asked about); `notify_at` (when the first email is due), `link_opened_at`, `verified_at`, `extended_at` and `cancelled_at` | one per request; the request, answers, addendum, `built_text` and `notify_at` are written once |
| `provider_messages`, `provider_message_requests` | each email or text sent to a provider (kind `asked` or `reminder`, channel, `via` `link` with the SHA-256 of its link token or `account` with none for a provider who signs in, the verification code's hash, expiry and attempts) and the requests it named with their role (`asked`, `reminder`, `withdrawn`) | a message's identity and token hash are written once; its requests are append-only (migration 0033) |
| `provider_devices` | a device a provider chose to remember after a code: practice, provider, the SHA-256 of the cookie's token, expiry (30 days), last use, `revoked_at`, address and device | written once but for last use and revocation |
| `addendum_drafts` | the provider's answers and wording while they work, one row per request; never part of the record | changed in place; removed when the request is signed |
| `approved_claims` | the claim frozen at each approval: codes with resolved pointers, E/M line, diagnoses with letters, billed codes as uploaded and as reviewed, every decision with its reason, the approver (id, name, role) and time, the analysis, model, prompt version, note text revision ids, document key and SHA-256 (`content`, `schema_version` 1) | one revision per approval; the database refuses updates and deletes |
| `claim_exports`, `claim_export_items` | each claims CSV or claim lines download: format, who, role, when, address, device, the stored file's key, name, size and SHA-256; one item per note with its snapshot and revision | written once; the database refuses updates and deletes |
| `clearinghouse_connections` | a practice's own clearinghouse: name, `transport` (`sftp` or `portal`), `usage` (`test` or `production`, ISA15 T or P), interchange sender and receiver qualifiers and ids, receiver name, and for SFTP the host, port, user name, `auth_kind` (`password` or `key`), the password or private key sealed in `secret`, the pinned host key (`host_key_sha256`) and the claim and response folders; one current row per practice | every column written once; a change is a new row and the old one gets `retired_at` and `retired_by`; the database refuses deletes (migration 0022) |
| `claim_details` | the patient and subscriber facts a person confirmed for one claim: patient name, birth date, sex and address, relationship to the subscriber (`18` self, `01` spouse, `19` child, `G8` other), member id, group number, the subscriber's name when not self, and who confirmed them | one revision per save, the latest applies; append-only |
| `claim_submissions`, `claim_submission_items` | each 837P file built: delivery (`sftp` or `download`), usage, sender, receiver, the interchange control number (unique per sender qualifier and id, rising), `batch_ref` (BHT03), the stored file's key, SHA-256 and size, claim count, total charge, who, role, address, device; one item per claim with its note, snapshot and revision, claim details revision, payer, `claim_ref` (CLM01), charge and line count | append-only |
| `claim_deliveries` | each attempt to hand a file over: `delivered` (SFTP), `failed` with the error, or `downloaded` by a person | append-only |
| `claim_ack_files`, `claim_acks` | each clearinghouse response file (SFTP or uploaded): kind (`999`, `277CA`, `other`, `unreadable`, `duplicate`), the SHA-256 of its remote name, the stored file's key, SHA-256 and size; each acknowledgment read from it: kind, level (`file` or `claim`), outcome (`accepted`, `rejected`, `pending`), the submission, item and note it belongs to when found, `claim_ref`, the payer claim number and the reasons | append-only |
| `provider_attestations` | each provider signature or level answer: the wording ticked, the note text revision ids shown, the text signed or shown, the answer (`signed`; `accept`, `addendum`, `approve`, `keep` on a visit level, `confirm` and `disagree` from before 0035), comment, address and device | written once; the database refuses updates and deletes; one answer per visit-level request (`uq_provider_attestations_level_request`, unique on `request_id` where the purpose is `level_change`, migration 0038; a second answers 409 "this request was already answered") |
| `review_comments`, `review_comment_removals` | comments on a finding key or the note (author, role, mentions) and the removal of one (who, role, when) | written once; a removal hides, never deletes; the database refuses updates and deletes |
| `audit_packages` | each audit package downloaded: stored key, SHA-256, size, file count, who, role, address, device | written once; the database refuses updates and deletes |
| `signatures` | each signature captured for a person (`user_id`) or a provider (`provider_id` with `practice_id`): source (`drawn`, `typed`, `uploaded`), typed name, image key, SHA-256, size, the Gemini check (or none for typed), address, device | written once; the database refuses updates, deletes and truncation |
| `signature_adoptions` | each time a person adopts a signature or a provider asks Bodha to remember one; the latest per owner is the signature in use | written once; the database refuses updates, deletes and truncation |
| `signing_events` | each signing (approval, compliance decision, provider addendum, provider level statement, sign-up agreement): the signer, typed name, role or credential, signature, document and record SHA-256s, time, address, device, verification `code`, the canonical `envelope`, its SHA-256, and the KMS `seal` with its key and algorithm | written once; the database refuses updates, deletes and truncation; removed only by a purge |
| `access_log` | every PHI read, change and export (who, what, when, from where); `actor_kind` is `user`, `provider` or `system` (intake and auto-approval); `chain_seq`, `prev_hash`, `row_hash` link each practice's entries | append-only, hash-chained per practice; entries past the practice's retention (7 to 10 years, never under 2557 days) are purged |
| `activity` | administrative changes (setup, team, MIPS list, practice measures by key and version, HQ), `changes` with before and after values for HQ practice updates | append-only, one hash chain; never deleted |
| `audit_chain_anchors` | where a purged chain prefix ended (chain, last sequence and hash, rows removed) | append-only |
| `recovery_codes` | hashed single-use two-step recovery codes per user | a new set marks the old one used; never deleted while the user exists |
| `practice_memberships` | one row per person per practice (unique `(user_id, practice_id)`): `role` (a staff role, or `provider` with `provider_id` naming the practice's provider: one live sign-in per provider, [0089](decisions/0089-provider-accounts.md)), `status` (`invited`, `active`, `blocked`), `invited_by`, `created_at`, `ended_at`; `realm` is fixed to `practice` and joins `users (id, realm)`, so HQ accounts hold none ([0037](decisions/0037-multi-practice-membership.md)) | current state; a removal, a leave or closing the practice sets `ended_at` and the row stays (never deleted, removed only by a purge); the history is in `access_log` |
| `auth_events` | every sign-in attempt and account security event: `kind`, `realm`, user and practice when known, SHA-256 of the lowercased email for failed sign-ins, IP, user agent, a short detail; never an email, password, code or token | append-only (stamped by Postgres, refused updates and deletes); practice rows follow the practice's access-log retention and the rest is kept 2557 days; each event of a known person is also written to that person's practices' access logs or HQ activity, which are hash-chained |
| `users.theme`, `users.text_size`, `users.reduce_motion` | the person's appearance: `system`, `light` or `dark`; `default`, `large` or `larger`; `system`, `on` or `off` (checked by the database; migration 0028) | current state, replaced by `PUT /api/auth/appearance`; a display preference, not a record ([0065](decisions/0065-appearance.md)) |
| `users.last_practice_id`, `sessions.practice_id` | the practice a person last worked in (where sign-in lands) and the practice each refresh session is in | changed by sign-in and a switch |
| `users.realm` | the account space: `hq` for the `hq` role, `practice` for every other role, computed by Postgres from `role`; an email is unique within a realm, so one person can hold an HQ account and a practice account under one email. `users.practice_id` and `users.role` are kept only for the release before 0013 and are never read for practice access | computed |
| `user_identities` | the sign-in service subject bound to a user (`provider` `google`, `microsoft` or `yahoo`, `subject`, and the user's `realm`, which a foreign key on `(user_id, realm)` keeps equal to the user's); one per user and provider, one user per provider subject in each realm | added on first use, deleted with the user |
| `inbox_items` | one item per person and practice: `kind`, note id when there is one, actor name and id, a payload limited per kind (`services.inbox.PAYLOAD_KEYS`, no PHI), `read_at` | `read_at` set once when read; removed only by `bodha_purge_practice` |
| `queue_views` | a person's saved queue views in a practice: name (unique per person and practice) and filters | added and deleted by the person (a preference, not a record); removed with the practice by `bodha_purge_practice` |
| `person_tours` | each tour a person finished or skipped: `user_id`, `tour` (`practice` or `hq`, the realm of the user), `version`, and `completed_at` or `skipped_at` (exactly one); primary key user, tour and version | written once: the first outcome of a version is kept; deleted with the user |
| `practices.ask_lower_acceptance`, `practices.ask_raise_approval`, `sample_percent_correct`, `sample_percent_lower`, `sample_pass_percent` | ask the provider to accept a lower approved visit level (on by default) or approve a higher one (off), and the sampled-approval shares (5% and 10%) and pass mark (95%); migration 0035 renamed `confirm_level_changes` and dropped `hold_until_confirmed` ([0088](decisions/0088-colour-groups-sampling-and-provider-level-steps.md)) | current setting; changes in `activity` |
| `notes.level_group`, `notes.sampleable`, `review_rounds`, `review_round_notes` | the note's colour group and whether it needs nothing but its level; each sampled round (group, share, pass mark, stored seed, drawer or none when Bodha drew it, status `checking`, `approvable`, `approved` or `ended`, widened once) and its notes (the reading drawn, sampled, result `agreed` or `changed`, who checked it, released, `skipped` when the round approval left it for one-by-one review; migration 0037) | rounds are work records, deleted with the practice; a result, its checker and a round's approver are written once |
| `practices.service_tier`, `chart_rate_cents` | the service tier: `complete` (every feature) or `coding` (kept by practices already on it; `queries` was retired: migration 0040 moved its practices to `complete` and migration 0043 replaced the check `ck_practices_service_tier_allowed` with `ck_practices_practice_tier_allowed`, which allows only `coding` and `complete`, as do the API and `set_service_tier`; `chart_usages.tier` still allows `queries` for charts read on it); new practices start on `complete`. The practice's own rate per chart in cents, null for the tier rate (Complete 50, Coding 20, `models.service_tiers.TIER_RATES_CENTS`); on `complete` an arranged rate makes the practice Enterprise. `services.service_tiers` keeps which checks each tier includes ([0071](decisions/0071-service-tiers.md), [0095](decisions/0095-two-plans.md)) | current setting; each change in `activity` (`service tier changed`; 0040 wrote one by Bodha per practice it moved) |
| `practices.closed_at`, `closed_by`, `purged_at` | when HQ closed the practice (stamped by Postgres, final) and when its records were purged | written once |
| `practices.signup` | how the practice began: `{"source": "hq"}`, or for self sign-up `source` `self`, `agreement_version`, `accepted_at`, `accepted_by` (user id), `method` (`email` or the provider) and `ip` | written once when the practice is created |
| `rate_events` | one row per counted attempt (bucket, hashed key, time) | deleted once outside the window |
| `intake_addresses` | a practice's email intake address: random `local_part` (16 base32 characters), who made it, `retired_at` and `retired_by`; at most one unretired per practice | columns written once (`bodha_write_once`); never deleted, removed with the practice by `bodha_purge_practice` |
| `intake_senders` | an allowed sender of a practice: `pattern` (an address, or a domain without `@`), `kind` (`address`, `domain`), who added it, `removed_at` and `removed_by`; unique while not removed | columns written once; never deleted, removed with the practice by a purge |
| `intake_messages` | one row per email and address: SES message key, practice and address (none for an unknown address), received time, the single `From` address (none for an unknown address), `outcome` (`accepted`, `refused`, `test`), `reason` when refused, accepted and refused file counts, per file the SHA-256, size, outcome, reason and note id, and the SES verdicts; never a subject, body or file name | append-only (refused updates, deletes and truncation); unique per message key and address |
| `intake_tests` | each Send a test: practice, address, SHA-256 of the token in the subject, who sent it, and once it arrives `arrived_at` and the message | columns written once; removed with the practice by a purge |
| `ehr_keys` | a practice's EHR signing key: random `key_set` (the JWKS address, kept across new keys), `algorithm` (`RS384`, `ES384`), the public JWK (its `kid` the RFC 7638 thumbprint), the private key sealed as `v1:<Fernet token>` under `EHR_KEY_ENCRYPTION_KEY`, who made it, `retired_at` and `retired_by`; at most one unretired per practice | columns written once; never deleted, removed with the practice by a purge |
| `ehr_connections` | each revision of a practice's EHR settings: `revision`, FHIR `base_url`, discovered `token_endpoint`, `client_id`, `scopes`, `note_types`, `start_date`, `paused`, `change` (`saved`, `paused`, `resumed`) and who made it; the highest revision is current ([0060](decisions/0060-ehr-connection-over-fhir.md)) | append-only; unique per practice and revision |
| `ehr_pull_runs` | each pull: the connection revision, the cursor it started from (`since`), then once finished `finished_at`, `outcome` (`succeeded`, `partial`, `failed`), `reason` when failed, the new `cursor` and the counts of pages, accepted, duplicates, refused and skipped documents | columns written once (a run is inserted at the start and finished once) |
| `ehr_documents` | each document a pull fetched: the run, FHIR ids of the DocumentReference and its version, the Encounter and the Practitioner, `outcome` (`accepted`, `duplicate`, `refused`), `reason` when refused, the note, its SHA-256 and size; never a patient reference or note text | append-only |
| `organizations` | a group of practices: name, `status` (`active`, `closed`, `purged`), the combined `plan` and `renews_on`, `closed_at` (stamped by Postgres, final), `closed_by`, `purged_at` ([0044](decisions/0044-organizations-and-domain-join.md)) | current state; never deleted (a purge leaves the row as a tombstone) |
| `practices.organization_id`, `practices.combined_billing` | the organization a practice belongs to (at most one) and whether the organization pays for it; a combined practice carries the organization's plan and renewal, copied whenever they change | current state; changes in `activity` |
| `organization_memberships` | organization admins: person, organization, `role` (`admin`), `added_by`, `ended_at`; `realm` fixed to `practice` | current state; removal and closing set `ended_at`; never deleted, removed only by `bodha_purge_organization` |
| `domain_claims` | an email domain claimed for a practice (by its admin, or by an organization admin with `organization_id`): random TXT token, the emailed link's hash, address and expiry, `verified_at` and `verified_via` (`dns`, `email`), `join_mode` (`off`, `request`, `auto`), `join_role`, `released_at`; one verified and unreleased claim per domain | current state; never deleted, removed with the practice or organization by a purge; history in `access_log` and `activity` |
| `domain_join_requests` | each request to join through a claimed domain (`pending`, `approved`, `declined`) and each automatic join (`joined`): claim, practice, name, email, role, the account, who decided and when | current state; never deleted, removed with the practice or organization by a purge |
| `sso_connections` | one SAML single sign-on set-up of a practice or an organization (exactly one owner, one live per owner): its fixed id (in the entity ID and ACS URL), who set it up, `removed_at`/`removed_by` | written once; removal only sets `removed_at`; removed with the owner by a purge ([0061](decisions/0061-saml-single-sign-on.md)) |
| `sso_versions` | each saved configuration: `version`, identity provider entity ID, sign-in URL, pinned certificates (base64 DER), metadata URL, claim ids, email and name attributes, `create_people` with `new_person_role`, `required`, `break_glass` user ids, `mfa_context`, author | append-only; the highest version is in force |
| `sso_assertions` | each assertion used: connection, SHA-256 of issuer and assertion ID (unique), when it expires | append-only; replay protection |
| `sessions.idp_two_step` | the session started after the identity provider asserted the configured two-step context | current state |
| `subscriptions` | a paid subscription of one practice or one organization (`practice_id` or `organization_id`, exactly one; one each): `provider` (`stripe`, `paypal`), customer and subscription ids, `plan`, `interval` (`monthly`, `annual`), `status` (`pending`, `active`, `past_due`, `canceled`, `expired`), `current_period_end`, `cancel_at_period_end`, `past_due_since` | current state, written from verified Stripe webhooks, and for PayPal by the confirm step, the monthly charges and PayPal's verified webhooks; history in `activity` |
| `billing_events` | each processed Stripe or PayPal webhook (primary key provider and event id, kind, received) | append-only; a repeat is ignored |
| `chart_usages` | one row per chart a paying practice had read: practice, note (unique), tier, rate in cents, whether it is the tier's listed rate, read time, `processor` (`stripe` or `paypal`, the subscription's when it was read) | append-only |
| `paypal_charges`, `paypal_charge_items`, `paypal_charge_attempts` | one charge per practice, saved PayPal account and month (amount, charts), the charts it covers (each chart in at most one charge) and each attempt (request id, outcome `completed`, `pending`, `declined` or `unanswered`, order id) | append-only; in the practice purge |
| `chart_usage_sends` | each attempt to send a chart to Stripe: practice, chart, outcome (`sent`, `failed`, `skipped`), detail | append-only |
| `remittances` | one 835 payment (ST/SE transaction) of an uploaded file: payer, payment date, file key, the file's SHA-256 (`file_sha256`) | one per payment; a file with several payments shares its key |
| `remittance_lines` | each service line paid: claim reference, patient, date of service, billed and paid codes and amounts (cents), CAS adjustments, status, the plan type whose appeal window applies (`appeal_plan_type`, appealable lines only), matched note; `appeal_by` holds the date written by uploads before migration 0007 | written once at upload |
| `audit_runs` | one blind audit or training set: purpose, scope, provider or specialty, period, notes requested, who started it, status (`done` once every note is coded) | one per draw |
| `audit_samples` | each sampled note of a run (`run_id`): reviewer, position, the frozen Bodha and claim references, the answer and its agreement | coded once |
| `practice_measures` | each version of a quality measure a practice defined itself: `measure_key` (`P001` to `P999`, never a CMS number), `version`, name, the practice's identifier, what puts a visit in scope and out of it, what the note must document to meet it, codes to report when met and when not met, `retired`, `created_by` ([0045](decisions/0045-practice-measures-and-usage-timing.md)) | append-only: an edit or a retirement is the next version; the database refuses updates, deletes and truncation (migration 0020); removed only with the practice by `bodha_purge_practice` |
| `usage_events` | usage timing without patient data: practice, person, the session's role, the browser's event id, `kind` (`task` or `stall`), `task` (`note_review`, `queue`, `upload`, `billing_export`), for a task its `outcome`, visible duration, time to first decision and counts of key and pointer inputs and of findings decided by keyboard or pointer, for a stall its `step` and length | append-only (stamped by Postgres, refused updates, deletes and truncation; migration 0020); a resent event id is ignored; removed only with the practice by `bodha_purge_practice` |

The models declare no ORM relationships, so a flush does not order inserts by foreign key and ids
are assigned at flush: flush a new row before adding rows that reference it.

The queued `analyses` row is the job. The worker records `attempts`, the latest `error` and timing on it,
and one `analysis_failures` row per failed attempt.

## Object storage (S3 or R2)

| Key | Content |
|---|---|
| `practices/{practice}/notes/{note}/document.pdf` | the uploaded PDF |
| `practices/{practice}/notes/{note}/document-r{revision}.pdf` | an amended PDF that replaced it; `revision` is its `note_texts` revision. Earlier PDFs are kept |
| `practices/{practice}/notes/{note}/document.docx` and `document-r{revision}.docx` | the Word file as sent, next to the PDF set from it (`object_store.word_original_key`); only when the note arrived as `.docx` ([0068](decisions/0068-word-notes.md)) |
| `practices/{practice}/notes/{note}/analyses/{revision}.json` | every raw model reply of that analysis |
| `practices/{practice}/notes/{note}/analyses/{revision}.prompt.json` | every request of that analysis exactly as sent (system instruction, rendered prompt, schema, temperature) and the document key and SHA-256; `analyses.prompt_sha256` is the SHA-256 of these bytes |
| `practices/{practice}/notes/{note}/words/{run}.json` | the words Textract read from the PDF's pages without text, `{"version": 1, "pages": [{"page", "lines": [[{"text", "left", "top", "width", "height"}]]}]}` in fractions of the page; `run` is its `ocr_runs` id ([0096](decisions/0096-highlights-on-scanned-pdfs.md)) |
| `practices/{practice}/exports/{export}.csv` or `.json` | the exact bytes of a claims export, as downloaded |
| `practices/{practice}/notes/{note}/audit-packages/{package}.zip` | an audit package as downloaded |
| `practices/{practice}/claim-files/{submission}.x12` | the exact bytes of an 837P file, as sent or downloaded |
| `practices/{practice}/claim-acks/{file}.x12` | a clearinghouse response (999, 277CA or anything else found in the response folder) as received |
| `practices/{practice}/remittances/{remittance}.835` | an uploaded 835 file as received (the id of its first payment) |
| `practices/{practice}/inbox/{provider folder}/{YYYY-MM-DD}/{file}.pdf` or `.docx` | a PDF or Word note dropped for automatic intake, named by the practice until the first poll that sees it renames it to `{sha256}.pdf` (`{sha256} - {CPT}.pdf` when the name carried a CPT code; `.docx` keeps its suffix) in the same folder; moved out once read |
| `practices/{practice}/evaluations/{run}/{case}-{attempt}.json` | the raw replies of each read of an evaluation case |
| `practices/{practice}/inbox/processed/{day}/{sha256}.pdf` or `.docx` | a dropped file that became a note (the note keeps its own copy) |
| `practices/{practice}/inbox/rejected/{day}/{sha256}{ext}` and `….reason.txt` | a dropped file that was refused, and the reason with its path after renaming |
| `ses-inbound/{message}` | in the inbound mail bucket (`EMAIL_INTAKE_BUCKET`), not the documents bucket: a raw email stored by SES for email intake (`{message}` is the SES message id); deleted by the worker once kept and recorded, and expired after 14 days if never read ([0046](decisions/0046-email-intake.md)) |
| `ses-inbound/{message}.json` | in the inbound mail bucket: its envelope from the intake function: envelope recipients and SES verdicts ([infra/ses_intake](../infra/ses_intake/README.md)); deleted with the message |
| `ses-retained/{message}` | every raw email received for intake, copied by the worker before it reads it |
| `archives/practices/{practice}/access-log.csv` | a purged practice's whole access log with its chain columns; its SHA-256 is in HQ activity |
| `people/{user}/signatures/{signature}.png` | a person's captured signature (one set per person across practices); removed when a purge removes the person |
| `practices/{practice}/signatures/{signature}.png` | a provider's signature captured on the secure link |

Keys carry ids only, never names. PDFs are opened in a new tab through signed links that expire after
`PDF_LINK_SECONDS`; note review's PDF view reads the bytes through the API instead,
`GET /api/notes/{id}/document/file` (note readers; the current `notes.file_key`, inline,
`Cache-Control: no-store, private`, a file name of `bodha-note-` and the note id's first eight characters,
and `opened PDF` in the access log, as the link writes; [0090](decisions/0090-original-pdf-in-note-review.md)), the
words of its scanned pages through `GET /api/notes/{id}/document/words` (Scanned pages, below), and a
signed-in provider's note page through `GET /api/my-notes/notes/{id}/document/file` (the same answer, only for a
note with a request the provider's page shows; [0097](decisions/0097-original-pdf-on-the-provider-note-page.md)).
The Word file a note arrived as is downloaded from note review through
`GET /api/notes/{id}/document/original` (the same readers; the original next to the current
`notes.file_key`, as an attachment named `bodha-note-<first eight>-original.docx`,
`Cache-Control: no-store, private`, `opened original Word file` in the access log; 404 when the current
document arrived as a PDF); the note header's `word_original` says whether that original exists
([0102](decisions/0102-engineering-leftovers-of-6-december.md)). The bucket is meant to run S3 Object Lock in governance mode with seven-year
retention, so no stored object version can be removed before then without a separate bypass permission.

## How a note flows

`notes.status` with the four lanes of a `ready` note (Lanes, below) and the claim states of an exported
note (Clearinghouse claims, below):

```mermaid
stateDiagram-v2
    [*] --> Queued: upload, watched folder, email or EHR pull
    Queued --> Reading: worker claims the analysis
    Reading --> Reading: timeout or model outage, analysis queued again in 30 s, 2 or 10 min
    Reading --> Failed: permanent error or attempts used up
    Failed --> Queued: Retry
    Reading --> Ready: review stored and placed
    state Ready {
        state "Ready to approve" as ApproveLane
        state "Needs a coder" as CoderLane
        state "Questions to send, Waiting on provider" as ProviderLane
        state "Compliance" as ComplianceLane
        [*] --> ComplianceLane: flagged, critical audit risk, two levels too high
        [*] --> ProviderLane: open questions or a sent request
        [*] --> CoderLane: code changes, or returned
        [*] --> ApproveLane: matches the note
        CoderLane --> ProviderLane: Ask provider
        ApproveLane --> ComplianceLane: Flag
        CoderLane --> ComplianceLane: Flag
        ComplianceLane --> ProviderLane: Ask for addendum
    }
    Ready --> Queued: signed addendum, replaced PDF or new payer, read again
    Ready --> Approved: Approve, Confirm or Keep, or Bodha auto
    Approved --> Ready: Reopen, before export
    Approved --> Exported: Export claim lines
    Approved --> Sent: Send claims or Download 837P
    Sent --> Accepted: 999 and 277CA accept
    Sent --> Approved: rejected, back to Ready to bill
    Queued --> Voided: Void
    Failed --> Voided: Void
    Ready --> Voided: Void, admins
    note right of Voided: An admin can also void an approved or exported note. Restore puts the earlier status back.
    note right of Sent: Sent and Accepted are claim states of an exported note, claim_status.state_of
```

1. `POST /api/uploads/preview` reads page 1 of each PDF and proposes provider, date of service, place,
   patient and payer with a confidence (Upload matching, below). `POST /api/uploads` takes each file's provider,
   date, place and payer (the form's fields are defaults), validates every file first (placement, PDF signature,
   size, billed codes, an active payer), stores the PDFs, and creates one batch per provider, date and place, with
   notes (each with its payer, else the provider's usual payer), billed code set revision 1 and a queued analysis each.
   The screen reads page one 20 files (20 MB) a request, two at once, and uploads 25 files (25 MB) a request, one
   after another, oldest date of service first; each request is its own transaction, and every request of one upload
   names the same `upload_run`, so a provider's day split across requests stays one batch and a request tried again
   after its answer was lost answers as it first did ([0101](decisions/0101-large-uploads.md)).
   A Word (`.docx`) note is set into a PDF first (`services.note_files.note_file` with `adapters.word_note`: the
   body's paragraphs and tables in order, headers and footers once, rendered reproducibly so the same file always
   gives the same SHA-256); the PDF is what every later step reads, and the `.docx` is stored next to it.
   Legacy `.doc`, password-protected, macro-enabled, malformed and over-large (unpacked) files are refused
   ([0068](decisions/0068-word-notes.md)).
2. The worker claims the analysis, takes the note texts from the latest `document` revision onward
   (or extracts the PDF text), attaches the original PDF so the model can read its layout while quoting only from the text (a scan with no text layer goes as the PDF alone), and calls `ai.review.review_note` with the
   practice's enabled checks that its service tier includes, the setting from the place of service, the billed codes, the
   practice MIPS scope (the CMS measures on its list and the latest version of each measure it defined itself)
   and the note's payer as plan type and family, or none ([0059](decisions/0059-payer-known-when-the-note-is-read.md)).
3. `services.findings.build_findings` turns the report into suggestions. Every suggested ICD-10-CM
   code must be billable in the release for the date of service; every CPT code must be on the CMS
   fee schedule list or an E/M family; every modifier must be in the allowed set for its code;
    otherwise the suggestion is marked for review. At place of service 02 or 10 an office answer for a visit
    billed in a nursing facility, hospital or home family is first recoded in that family
    (`services.telehealth_visits`, [0080](decisions/0080-coding-rule-fixes.md)). The visit level is locked to verified evidence
   ([0078](decisions/0078-evidence-locked-visit-levels.md)): `ai.review` keeps only the itemised E/M
   evidence whose quotes are in the note text (`ai.evidence.verified_em` with `core.quotes.NoteQuotes`,
   the rest in `em.unverified`); `services.em_evidence.count_evidence` counts it conservatively and
   `codes.mdm` turns it into the three element levels (2 of 3); `services.visit_level.em_finding` takes
   the lowest of the model's code, the verified evidence (the higher of MDM and counted total time) and a
   lower billed-code review verdict, shows "Visit level could not be confirmed" when nothing counts, and
   suggests a raise only on MDM, without a Critical audit risk and one level up, kept at the billed code
   by default. The finding's `detail.rail` says what lowered it (`mdm`, `time`, `code_review`), its
   reasoning opens "Billed X; the note supports Y because ...", and `detail.levels`, `gaps`,
   `evidence_items` and `unverified` feed the visit-level card; an upcoded visit adds `level:` questions
   (`services.level_questions`) and every code finding carries `detail.why`
   (`services.finding_why` with `codes.rule_sources`, [0079](decisions/0079-visit-level-card-and-why.md)).
   A CDI gap or query that names a billed code keeps it in `detail.billed_code`
   ([0067](decisions/0067-billed-level-rails-and-cdi-against-billed-codes.md)). The CDI part also carries
   `refinedAssessmentPlan` (`ai.cdi.coder_reference` drops one that names a code, a level or money);
   the note view sends it as `analysis.cdi.refinedAssessmentPlan` for the coder only
   ([0072](decisions/0072-refined-assessment-and-plan-for-the-coder.md)).
   Before the findings are built, the patient the model read is adopted and `services.passage_index.index_note`
   indexes the note's latest `document` text for copied text under a per-practice advisory lock (only when that
   revision is new; addenda never count). `services.copied_text.copied_text_findings` then adds an `audit_risk`
   finding, High or Medium and never Critical, for each passage the provider used for three patients within the
   practice's copied-text window (`services.copied_text_window.practice_window_days`: the longer of 60 days and
   its longest repeat-visit window, at most the 180 days passages are kept,
   [0099](decisions/0099-copied-text-window-follows-repeat-visits.md)), each history or assessment carried forward
   unchanged for the patient's last three visits, and each total-time statement repeated word for word for three
   patients ([0083](decisions/0083-copied-text-across-notes.md)). `services.repeat_visits.repeat_visit_findings` adds a
   Medium `audit_risk` (`repeat_visit:<code>`) when the provider's visits for the patient key with the note's
   first billed ICD-10-CM code reach any of the practice's repeat visit windows and the note's assessment and
   plan passages match the previous such visit's by exact hash or SimHash
   ([0091](decisions/0091-repeat-visit-windows.md)). `pattern_findings.outside_ai_findings` reads the PDF page by
   page (`adapters.pdf_text.read_pdf_pages`, or the stored document text for a scan) and adds one `outside_ai`
   `audit_risk` when a page header or footer line or the PDF's Title, Producer or Creator names a chatbot (High),
   or two kinds of weak sign (em-dash density, markdown left in, chatbot wording) come together (Medium)
   ([0100](decisions/0100-notes-from-outside-ai-tools.md)). All three are audit findings, added only when the read
   asked for the audit section (`services.pattern_findings`); copied text and repeat visits run again when the
   billed codes are edited, and the outside-AI finding is copied from the reading it replaces. After the
   read or the edit, `services.repeat_visit_refresh.refresh_later_visits` derives the repeat-visit finding again
   for the provider's `ready` notes of the patient key within the longest window after this note, writing a
   revision with reason `repeat_visits` only where it changed, so the order notes are read in does not matter.
   No model is called.
4. `services.routing.place` chooses the lane: compliance (flagged, a Critical audit risk, or the
   visit level two or more levels too high and not cleared), waiting on the provider, returned by
   compliance (needs a coder with reason `returned`, until approved or flagged again), needs a coder
   (any code change), questions to send, or ready to approve. When the billed list has no ICD-10-CM
   code (`billed_diagnoses=False`), documented supported diagnoses join the claim without counting as
   code changes.
5. People decide. The claim is always derived: billed codes plus the latest decision on each
   suggestion, with the latest diagnosis pointers on each procedure line. A choice that departs from
   Bodha needs a reason (Review audit trail, below). Approval writes a final code set revision and an
   approved claim snapshot. Until export an approval can be undone (`POST /api/notes/{id}/reopen`, or
   `POST /api/notes/reopen` for several, all or none); the final code set and the snapshot stay as
   history and `reopened` is logged.
6. Asking the provider stores the questions and emails or texts a link whose token travels in the
   URL fragment. The provider confirms a one-time code sent to the contact on file, answers, and
   signs; the answers become a new note text revision and a new analysis is queued.

The review of one note (steps 2 to 4), and the claim checks a person reads beside it:

```mermaid
sequenceDiagram
    autonumber
    participant W as Worker
    participant DB as Postgres
    participant S3 as Documents bucket
    participant G as Gemini
    actor C as Person in note review
    participant API
    W->>DB: claim the oldest due analysis of the practice with the fewest reads running, FOR UPDATE SKIP LOCKED, note to reading
    W->>DB: note texts from the latest document revision, latest billed code set
    W->>S3: the PDF, attached so the model sees the layout
    W->>DB: enabled checks, MIPS scope with the practice's own measures, the note's payer
    Note over W: The prompt context holds the sections, setting and place, visit type, billed codes with modifiers and units, the payer plan type and family or none, practice measures, and the practice's coding and documentation rules, all quoted as data
    W->>G: one bundled structured call for E/M, diagnoses, code review, CDI, audit, MIPS and HCC
    G-->>W: JSON report
    opt a required section is missing or invalid
        W->>G: top-up call for those sections only
        G-->>W: JSON
    end
    W->>S3: raw replies and the exact request, prompt SHA-256 on the analysis
    W->>DB: analysis succeeded with tokens and cost, earlier runs superseded
    W->>DB: passages of the document text, fingerprinted and clustered under the practice's lock
    W->>W: build_findings checks the ICD-10-CM release for the date of service, CMS code list, modifiers, prolonged time, CMS-HCC V28
    W->>DB: suggestions with reasoning and evidence, copied-text audit risks among them
    W->>W: routing.place chooses the lane, estimates.impact_cents
    W->>DB: lane, reason, headline, impact, status ready
    opt provider has earned autonomy and the note matches
        W->>DB: final code set and approved access entry by Bodha (auto)
    end
    C->>API: open the note, GET claim-checks
    API->>DB: current claim from the billed codes and the latest decisions
    API->>API: NCCI PTP, add-on and MUE edits for the date of service, payer_flags for the note's payer
    API-->>C: advisory edits and flags, no lane change
```

## Records: replaced PDFs, retention, voids and closing a practice

How records are kept for at least seven years and how tampering would show:

```mermaid
flowchart TB
    subgraph database["Postgres"]
        write["api or worker writes a row"]
        stamp["bodha_stamp: created_at from the database clock"]
        guards{"UPDATE, DELETE or TRUNCATE on a retained row?"}
        refused["Refused by bodha_append_only, bodha_write_once, bodha_no_delete, bodha_no_truncate"]
        chain["bodha_chain: access_log per practice and activity, row_hash = sha256 of prev_hash and content"]
        verify["Verify audit log on HQ Activity: bodha_verify_audit_log"]
        write --> stamp --> guards
        guards -->|"yes, unless the schema owner set bodha.maintenance"| refused
        write --> chain --> verify
    end
    subgraph storage["S3 and backups"]
        objects["PDFs, raw replies, prompts, exports, 837P files, kept raw mail"]
        lock["Versioning and Object Lock in governance mode, 2557 days"]
        instance[("The RDS instance")]
        pitr["Automated backups: point in time, 35 days"]
        monthly["AWS Backup: monthly snapshot in the locked records vault, 2557 days"]
        objects --> lock
        instance --> pitr
        instance --> monthly
    end
    subgraph purge["Purge floor"]
        daily["Worker, daily: bodha_purge_access_log and bodha_purge_auth_events"]
        closed["HQ closes a practice: closed_at stamped, final"]
        wait["RETENTION_DAYS after closed_at, never under 2557"]
        purged["HQ purge: access log archived as CSV, bodha_purge_practice, objects removed"]
        floor["Each purge function refuses a cutoff younger than 2557 days"]
        closed --> wait --> purged
        daily --> floor
        purged --> floor
    end
```

| Piece | Flow |
|---|---|
| Replace a PDF | `POST /api/notes/{id}/document` (admins and coders; `services.records.replace_document`). Refused for an exported or voided note, a note being read, an open provider request, a file that is not a PDF or a Word `.docx` (set into a PDF as on upload) or is too large, the same file, or a file another note already holds. The new PDF is stored under `document-r{n}.pdf` (a Word original under `document-r{n}.docx`) and becomes `notes.file_key`; the old object stays. A `document` text revision `n` holds the extracted text, or an empty string for a scan. Queued analyses of the note become `superseded`, a new one is queued with reason `document`, the note returns to `queued` (an approval is cleared) and the access log records `replaced PDF`. The note view shows the texts from the latest document onward |
| Void a note | `POST /api/notes/void` `{note_ids, reason}` (admins and coders; `services.note_voids.void_notes`): status `voided`, the earlier status in `status_before_void`, `voided_at`, `voided_by`, `void_reason`; queued analyses become `superseded`; one `note_changes` row and `voided note` in the access log per note; every row and file stays. A coder voids only a note never read (`queued` or `failed`, no current analysis); an admin any note but one being read; a note with an open provider request is refused. Voided notes leave every work list, count and batch total; search still finds them. `POST /api/notes/{id}/restore` `{reason}` (admins) puts the earlier status back (queued means a new read), refused while another note holds the same PDF; `uq_notes_practice_file` lets a voided PDF be uploaded again |
| Void a batch | `POST /api/batches/{id}/void` `{reason}` (admins; `services.batch_voids.void_batch`, [0107](decisions/0107-batch-void-sample-presets-and-window-rows.md)): the reason is `uploaded_by_mistake`, `wrong_provider_or_date` or `uploaded_twice`, stored on each note as its label. A batch of another practice answers 404. In one transaction the batch's notes are locked in id order, then the open review rounds they belong to in round id order, and every note the single-note rule lets through is voided exactly as above (its `note_changes` row, its `voided note` access-log line, its queued analyses superseded, its round membership released). The answer lists `voided`, `already_voided` and `refused` with each note's reason (`reading`, `provider_request`); a refused note stays as it was and the batch stays in Recent uploads with it. Activity `batch voided` ("batch {id}: 2 voided, 1 refused (Uploaded by mistake)") is written only when a note was voided, so a second call changes nothing |
| Access-log retention | `practices.access_log_years`, 7 (default) to 10, set by an admin on Settings, Security (`PUT /api/practice/security`). `services.retention.purge_access_logs(db, now)` asks `bodha_purge_access_log(practice, cutoff)` per practice, the cutoff being the earlier of the start of the practice-local day that many years before `now` and the database time minus `RETENTION_DAYS`; the function refuses a cutoff later than 2557 days before its clock, removes a prefix of the practice's chain and writes an `audit_chain_anchors` row. `bodha_purge_auth_events` removes the practice's `auth_events` before the same cutoff, and those of no practice 2557 days back, under the same floor. The worker calls them once a day |
| Close a practice | HQ only, after the practice is `ended` or `blocked` and has no live subscription: `POST /api/hq/practices/{id}/close` `{confirm_name}`. `services.retention.close_practice` ends every member's sessions in the practice and their memberships (`ended_at`), cancels open provider requests, supersedes queued analyses, sets status `closed` and `closed_at` (Postgres stamps it; trigger `bodha_closure` keeps it final) and writes `practice closed`. Every row and file stays; sign-in and intake stop because the practice is not open |
| Purge a practice | HQ only: `POST /api/hq/practices/{id}/purge` `{confirm_name}`, refused until `RETENTION_DAYS` (at least 2557) after `closed_at` by the database clock. `services.retention.purge_practice` writes the access log with its chain columns to `archives/practices/{id}/access-log.csv`, calls `bodha_purge_practice` (`SECURITY DEFINER`; deletes the practice's rows in foreign-key order: signing events, signature adoptions and signatures, with those of the people leaving with it (migration 0017), review records, returns to the coder (migration 0018), note children, drafts, provider messages and remembered devices (migration 0033), addendum requests, approved claims, analyses and code sets, notes, batches, providers, MIPS list, access log, subscription, its inbox items and saved queue views and those of the people leaving with it (migration 0016), its domain join requests and domain claims (migration 0019), the sessions and auth events in it, its memberships, and the accounts, tokens, recovery codes and identities of people who belong to no other practice and administer no organization (their tours go by cascade); it marks the practice `purged`, the row staying), writes `practice purged` with the rows removed and the archive's entry count and SHA-256, and then removes every object under `practices/{id}/` and the stored signatures (`people/{user}/`) of the people it removed. HQ activity is never deleted |
| Orphan sweep | `services.file_sweep.sweep_orphan_files(db, store, now) -> int` (objects deleted), once a day from the worker under a Postgres advisory lock on its own connection, so one worker sweeps at a time. It lists the practice folders under `practices/` and each folder page by page (`ListingStore.list_folders`, `object_pages`). In the folder of a practice that has a row, an object older than 24 hours (S3 `LastModified`) of a known shape is deleted only when its owner has no row: anything under `notes/{note}/` is kept while the note exists (voided or not), `remittances/{id}.835` while the remittance exists, `evaluations/{run}/…` while the run exists. The intake folders and keys of any other shape (claim files and clearinghouse responses among them) are left alone, and a folder whose practice has no row is never emptied. After a purge the practice's tombstone row has no notes, so whatever the purge failed to remove goes. One log line with counts only: `deleted`, `kept`, `recent`, `intake`, `unknown`, `unknown_folders` |
| Database guards | Migration 0015: `bodha_stamp` (append-only tables take `created_at` from `clock_timestamp()`), `bodha_append_only` (no UPDATE or DELETE on `decisions`, `code_sets`, `suggestions`, `note_texts`, `access_log`, `activity`, `billing_events`, `remittance_lines`, `batches`, `analysis_failures`, `note_changes`, `audit_chain_anchors`, `auth_events` and the review records `approved_claims`, `claim_exports`, `claim_export_items`, `provider_attestations`, `review_comments`, `review_comment_removals`, `audit_packages`, whose update-only guard from 0013 it replaces), `bodha_write_once` (outcome and cost columns of `analyses`, every column of `remittances`, the request, purpose, snapshot and signed answer of `addendum_requests`, with its built text and first-email time since migration 0033, and since migration 0037 a round note's result, checker and check time and a round's approver and approval time), `bodha_no_delete` (those and `notes`, `practices`, `users`, `providers`, `subscriptions`, `audit_runs`, `audit_samples`, `eval_runs`, `practice_memberships`), `bodha_no_truncate`. A change passes only when the transaction set `bodha.maintenance = 'on'` and the role owns the table, which the runtime role never does. The copied-text tables (`passage_notes`, `passages`, `passage_clusters`, migration 0032) are derived from `note_texts` and carry none of these guards; the runtime role may update and delete them ([0083](decisions/0083-copied-text-across-notes.md)) |
| Hash chains | `bodha_chain` links each `access_log` row to the previous one of its practice and each `activity` row to the previous one: `row_hash = sha256(prev_hash || content)`, the content a fixed `jsonb` array of the row's columns with the time in UTC, under an advisory lock per chain. `bodha_verify_audit_log()` reports, per chain, the entries checked, the head sequence and hash, and the first missing sequence, broken link or changed row. `POST /api/hq/audit-log/verify` (HQ) returns that with practice names and writes `audit log verified` |
| Access log for auditors | `GET /api/access-log` (admins, compliance) with `start`, `end` (practice days, default today), `user_id`, `action`, `note_id`, `patient` (name contains), `birth_date` (through the notes' patient fields), `offset`; answers the actions seen in the range. `POST /api/access-log/export` with the same filters returns CSV with the chain columns, at most 100,000 rows. Each view and export writes `viewed access log` or `exported access log` naming the range and the filters used, never their values |
| HQ team | `/hq/team` (HQ only): `GET /api/hq/team` lists the HQ accounts (name, email, status, two-step, last active); `POST /api/hq/team` `{name, email}` creates an `invited` HQ user and sends the set-password invite on `ADMIN_URL` (409 when the email is taken in the HQ account space); `POST /api/hq/team/{id}/resend-invite` resends a pending one; `PATCH /api/hq/team/{id}` `{blocked}` deactivates (ending every session) or reactivates. Deactivating yourself is refused (403), and so is deactivating the last active HQ account (409, under a lock on the HQ rows). Each writes `activity`. `python -m app.scripts.invite_hq "Full Name <email>" ...` does the same from a one-off task: it invites new people, resends pending invites, renames an existing HQ account whose name differs and leaves active ones alone, printing one line per person (name, outcome, user id) |
| HQ administration | `/api/hq/practices` rows carry the first admin (`admin_name`, `admin_email`, `admin_status`; a blocked admin only when no other). `POST /api/hq/practices/{id}/admin-link` resends an invited admin's invite or sends an active admin a password reset; `POST /api/hq/practices/{id}/renew` `{until, plan}` sets `renews_on` (a day after today in the practice's time zone, or none for no end date) and, when `plan` is given, the plan in the same transaction; the status follows the plan (`services.hq.status_for_plan`: a `trial` or `active` practice becomes `trial` on the trial plan and `active` on any other; HQ's Edit applies the same rule unless it names a status), refused for a combined practice or while a subscription is live ([0056](decisions/0056-hq-plan-on-renewal-and-status-follows-plan.md)). Both write `activity`. `POST /api/hq/practices/{id}/admins` `{name, email, reason}` (`services.hq_admins`) gives an existing practice account an admin membership (or makes an existing member admin, unblocking them), or invites a new email as admin; the practice's other active admins are emailed that HQ added an admin; HQ activity and the practice's access log record `admin appointed by HQ` with the person and the reason. Creating a practice for an email that already has a practice account makes that account its admin instead of refusing |
| HQ organizations | `/hq/organizations` and `/hq/organizations/{id}` (HQ only): `GET /api/hq/organizations` (rows with practices, combined practices, admins, providers billed, plan, renewal, billing, closing and purge dates), `GET /api/hq/organizations/{id}` (the row, its practices, admins and combined plan), `POST` (name, plan), `PATCH` (name, plan), `POST .../renew` `{until, plan}` (refused while its subscription is live; every combined practice follows), `POST`/`DELETE .../practices` (attach, detach), `PUT .../practices/{pid}/billing`, `POST`/`DELETE .../admins` (existing practice accounts, with a reason), `POST .../close` and `.../purge` (`services.organization_retention`); the Spend tab reads `GET /api/hq/expenditure?organization_id=` ([0044](decisions/0044-organizations-and-domain-join.md)) |
| HQ practice page and search | `/hq/practices/{id}` (HQ only): `GET /api/hq/practices/{id}` answers the practices-list row and the places the practice uses (code, name, active, providers whose usual place it is, notes); `GET /api/hq/practices/{id}/people` its live memberships (name, email, role, status, two-step, last active); the Spend tab reads `GET /api/hq/expenditure?practice_id=`, Activity `GET /api/hq/activity?practice_id=`; Renew and Add admin reuse their routes. The practices table, the overview's needs-attention items and the busiest list link to it. `GET /api/hq/search?q=` (2 to 100 characters, wildcards escaped) matches organization and practice names and the emails and names of practice accounts, each person with their practices and roles; Ctrl+K, `/` and the sidebar Search open it on the HQ host |
| Paging | `/api/batches` (50, newest first along the index on `batches (practice_id, created_at)` that Today's latest uploads also read, migration 0041), `/api/billing` (100, the export still takes up to 500), `/api/hq/activity` (100, filtered by `practice_id` and `action` on the server, with the list of actions) and `/api/access-log` (200) take `offset` and answer `items`, `total`, `offset`, `page_size` |

Decisions: [0011](decisions/0011-practice-deletion-and-retention.md), [0038](decisions/0038-seven-year-retention-and-tamper-evidence.md).

## Practice setup: credentialing and payers

| Piece | Flow |
|---|---|
| Credentialing | `providers.details` holds `taxonomy_code` (NUCC, 10 characters ending in X), `license_number` with `license_state` (US state or territory), `dea_number` (DEA check digit), `bills_under` (`individual` or `group`), `group_npi` (NPI check digit), `supervising_physician` and `signature_on_file`; `services.provider_details.validated_details` checks them for the provider dialog and for CSV import, where they are extra columns. Editing a provider without `details` keeps them |
| First steps | `practices.setup["first_run"]` keeps when the admin first saved the checks (`checks`), the security settings (`security`) and hid the checklist (`dismissed`); `GET /api/practice/setup` answers them as booleans in `first_run`, `PUT /api/practice/checks` and `PUT /api/practice/security` set theirs, and `PUT /api/practice/first-run/dismissed` (admins) sets `dismissed`, refused (409) until the practice has an active provider. Today's checklist reads these with the providers section, the payer list, `GET /api/team` (more than one member) and `GET /api/plan` (`active`, `canceling`, `past_due` or `managed`) ([0041](decisions/0041-streamlined-navigation-and-first-day.md)) |
| Practice details | `practices.setup["practice_details"]`: `legal_name`, `tax_id` (EIN), `group_npi`, `taxonomy_code` (optional), `address` (the street line), `address_line_2` (optional), `city`, `state`, `zip` (five digits or ZIP+4), `phone` and `billing_contact`, checked when filled (`services.billing_profile.validated_practice_details`); `optional` on each section lists the fields its completeness ignores. `billing_profile` reads them as the 837P billing provider and submitter (digits only; the billing provider needs ZIP+4) |
| Repeat visits | `practices.setup["repeat_visits"]`: `version` (2), `windows` (`visits` 2 to 50, `days` 1 to 365, at most 5, each with its own days, sorted by days), `skip_specialties` (at most 20 names of 1 to 80 characters, once each in any case) and `include_facility_rounds` (version 1 values read it as off); no migration. A practice without the key uses 4 in 7, 6 in 30 and 10 in 90 days with Cardiology not checked; a hospital inpatient visit (place of service 21) skips windows of 7 days or fewer unless hospital rounds are included (the setting keeps its stored name `include_facility_rounds`); an unknown version or a stored value the rules refuse raises instead of falling back (`services.repeat_visit_settings`). `GET /api/practice/repeat-visits` (practice roles) and `PUT` (admins, every field required, 422 on a refusal) answer `{windows, skip_specialties, include_facility_rounds, copied_text_days}` (the practice's copied-text window, derived, not stored, [0099](decisions/0099-copied-text-window-follows-repeat-visits.md)); a save writes `repeat visits saved` to activity and derives the repeat-visit finding again for the practice's `ready` notes (`services.repeat_visit_refresh`, [0091](decisions/0091-repeat-visit-windows.md)) |
| Charge schedule | `practices.setup["charge_schedule"]`: CPT or HCPCS code to charge in cents, more than $0 and at most $99,999.99, at most 2000 codes (`services.charge_schedule`; `GET /api/practice/charges`, `PUT` and `DELETE /api/practice/charges/{code}`, `POST /api/practice/charges/import {csv}` with a code column and a charge column, admins; writes `charge set`, `charge removed`, `charges imported` to activity). A line's charge is the code's charge times its units |
| Payers | `practices.setup["payers"]["list"]`: `id`, `name` (unique, any case), `payer_id` (2 to 15 letters, digits or hyphens, stored in capitals), `plan_type` (`commercial`, `medicare`, `medicare_advantage`, `medicaid`, `other`), `claim_filing` (an SBR09 claim filing indicator, or null to use the plan type's: CI, MB, 16, MC; `other` needs one) and `active`, changed through `POST`, `PUT` and `DELETE /api/practice/payers` (`services.payers`). The Insurance payers section is complete with its clearinghouse and EFT/ERA fields and at least one active payer; saving those fields keeps the list |
| Usual payer | `providers.payer` (migration 0026): an active payer of the practice, set in the provider dialog (`POST` and `PUT /api/providers` take `payer`; another value is 422 `choose an active payor`) and answered by `GET /api/providers`. It becomes the note's payer when an upload or intake chooses none; removing or turning off a payer clears it from every provider ([0059](decisions/0059-payer-known-when-the-note-is-read.md)) |
| Removing a provider | `DELETE /api/providers/{id}` (practice admins) answers `{outcome}`. `services.provider_removal.remove_provider` looks for any row that points at the provider, finding every such column from the foreign keys in the model metadata (notes, batches, requests, messages, devices, signatures, attestations, passages, audit runs), so a new table is covered without a list to keep. With none it turns the provider off, stamps `providers.removed_at` (migration 0034; a removed provider is never active), drops its intake folders and records `provider removed` (`removed`): the row stays, because `providers` is a retained table that refuses DELETE ([0038](decisions/0038-seven-year-retention-and-tamper-evidence.md)), but `GET /api/providers` no longer lists it and an edit or a second removal is 404. Otherwise it only turns the provider off and records `provider made inactive` (`deactivated`), so notes and claims keep their provider ([0087](decisions/0087-wider-screens-and-quicker-setup.md)) |

## Modifiers, add-on codes and risk adjustment

| Piece | Flow |
|---|---|
| Modifiers | The E/M answer names each modifier and its code. `services.code_additions` keeps those in `codes/modifiers.py` (visit or procedure set, less those limited to other codes, and B1, B2, BB and BC only for dates of service from 2027) for a code on the claim as a `modifier` suggestion (`add`, code before to code with modifier); a visit modifier follows the suggested level. Others become `review` suggestions. `routing.claim` appends accepted modifiers to the claim's E/M code or to the named code |
| Add-on codes | Each add-on the E/M answer names becomes a `code_review` suggestion (`add`, `addon:<code>`) when `is_known_cpt` accepts it, its units are 1 to 99 and it is not billed; otherwise `review`. Accepted ones are added to the claim once, with the units the answer gives (`detail.units`) |
| Prolonged time | `codes/prolonged.py`: 99417 and 99418 (CPT, other payers) and G2212, G0316, G0317 and G0318 (Medicare), each with its visit codes and the total time of its first unit (`FIRST_UNIT_MINUTES`; 99417 with 99205 at 75 minutes, G0317 with 99310 at 85), one more unit per further full 15 minutes, only with a level chosen by time ([0080](decisions/0080-coding-rule-fixes.md)). A suggested prolonged code is `add` only when the supported visit code, the answer's `Time` basis, its total time and the units all fit (`prolonged_problem`), otherwise `review`. A billed one the answer does not support becomes `cpt:<code>` `remove`, or `replace` to the same code with `detail.units` when only the units differ; `routing.claim` applies those units. 99417 and 99418 are in the code list although CMS lists them as not valid for Medicare ([0054](decisions/0054-prolonged-service-99417.md)) |
| Units | `Code.units` (1 to 99) rides in the code set JSON (`"units"`, absent means 1). Code lists read `96127x2`, `96127 x 2` or `96127×2`; labels show `96127 ×2`; the CSV `cpt` column writes `96127x2`. `routing.claim` keeps units through replacements and modifiers |
| Risk adjustment | With the `hcc` check, the model lists suspected conditions only. `codes/hcc.py` loads the vendored CMS-HCC V28 files for the payment year (date of service year + 1), maps billed and documented ICD-10-CM codes to payment HCCs with the CMS age and sex edits and hierarchies, and scores both sets from the CMS relative factors: the community non-dual aged or disabled segment, or the institutional segment, estimated, when the place of service is 32 (Bodha cannot see the MDS assessments CMS uses; [0080](decisions/0080-coding-rule-fixes.md)). The age is the age on 1 February of the payment year (`payment_year_age`) when the model read a date of birth in the note (`patient.birth_date`, kept on `notes.patient_birth_date` when not after the date of service); otherwise the age in the note, and the summary carries `age_from` `note` ("Age from note"). Only the PY2027 initial mapping is published and vendored, so FY2027 codes map to no HCC. `services.risk_adjustment` stores the result as one `diagnosis` suggestion with key `hcc` (action `info`, with `age` and `age_from`) and each new suspected condition as a `diagnosis` question (`hcc:<code>`, `ask`) |
| MIPS status | Each eligible measure carries `met`, `missing` or `not_applicable`; the suggestion detail holds it. A practice-defined measure carries `practiceMeasure` (key, version, identifier) and the practice's codes; see Quality measures and usage timing |

Decision: [0010](decisions/0010-modifiers-add-ons-and-hcc.md), units in [0014](decisions/0014-units-and-medicare-national-estimates.md).

## Medicare national estimates

Every amount is an estimate of the Medicare national amount, never the practice's payment.

| Piece | Flow |
|---|---|
| Data | `codes/fees.py` loads `codes/data/pfs_rvu_<year>.tsv.gz` for 2026 (CMS CY 2026 PFS RVU26D, nonQPP PPRRVU, conversion factor 33.4009) and 2027 (RVU27A, conversion factor 32.6286; nursing facility visits carry the same practice expense in and out of a facility), blank-modifier rows with global days, after checking each against its manifest (SHA-256, code counts), once per process; `tools/vendor_pfs_rvu.py` rebuilds them |
| Amount | per unit (work + practice expense + malpractice RVU) × conversion factor, rounded to the cent, times units; facility or non-facility practice expense from the place of service (`rate_setting_for`, Claims Processing Manual ch. 12 §20.4.2). Status other than A, R, T, zero RVUs, a payment-changing modifier, an unknown place or another calendar year give no amount. From 2027 a claim with an office visit and a procedure of 0-day global period pays its office visit and 0-day lines, all but the highest of them, at 80%, and other lines in full; an office or home visit with B1 or B2 adds 16% or 32% of its RVUs (CY 2027 PFS final rule; [0081](decisions/0081-medicare-2027-changes.md)) |
| Note review | `services.estimates.note_estimate` prices the latest billed codes and the derived claim; the note detail carries `estimate` (release, setting, both sides with lines, unpriced codes, difference) |
| Billing | each row carries `estimate`, the priced total of its final codes |
| Queue | `refresh_placement` stores `notes.impact_cents`: the derived claim (current findings and choices) minus the latest billed codes, in cents (`estimates.impact_cents`), or null when neither side has a priced line; it follows every decision. Notes placed before migration 0016 get theirs at their next placement |
| Insights | `estimates`: the claim minus billed difference across notes approved in the period, and per provider; `people`: per approver, approvals, median minutes from the current analysis finishing to approval, and claims changed in review (`claim_changes`) |
| Providers by month | `GET /api/insights/providers?month=YYYY-MM` (insight readers; the practice's current month by default). `services.provider_month` takes the visits not voided whose date of service is in the month (`core/calendar.month_bounds`) and counts per provider: notes; matched, billed too high and too low from the current E/M finding (keep, lower, raise); sent to provider (a questions request sent, answered or expired); flagged (`flagged_by` set); high risk (a Critical audit risk on the current analysis); straight to billing (approved or exported, final claim equal to the billed codes, never asked or flagged); and the notes on which the provider answered a visit-level request with each choice (`provider_attestations` of purpose `level_change`: `accept` accepted the lower level, `addendum` added an addendum, `approve` approved the higher level, `keep` kept the billed level). Decisions [0069](decisions/0069-providers-by-month.md), [0093](decisions/0093-provider-answers-round-agreement-and-remind-all.md) |
| Flagged providers | The Compliance page reads the same month report and keeps the providers with a flagged note. `GET /api/compliance/providers/{provider_id}/flagged?month=YYYY-MM` (admin and compliance; 404 for a provider of another practice, 422 for a bad month) lists that provider's flagged visits in the month with the same visit rule (not voided, date of service in the month, `flagged_by` set): patient, file name, date of service, status, lane, reason, headline, who flagged and the reason as recorded, the latest `note_changes` flag row with a value, so it survives compliance clearing `flag_reason`. It writes `listed flagged notes` to the access log. Decision [0073](decisions/0073-flagged-providers-on-compliance.md) |

Decision: [0014](decisions/0014-units-and-medicare-national-estimates.md).

## Gemini endpoint

`GEMINI_BACKEND` chooses the Gemini Developer API (`developer`, API key, Files API for PDFs over
14 MiB) or Vertex AI (`vertex`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`, Application
Default Credentials, PDFs inline up to 50 MiB; a larger PDF fails for good with "PDF too large for
Vertex inline; split it"). PHI goes through Vertex under Google's BAA. Decision:
[0012](decisions/0012-vertex-ai.md). `demo` answers with canned reviews (`adapters/demo_model.py`)
and is refused at start-up when `APP_ENVIRONMENT` is `production` (the default):
[0023](decisions/0023-demo-model-backend.md).

## Model spend

Decision: [0035](decisions/0035-model-spend-per-provider.md).

| Piece | How it works |
|---|---|
| Prices | `MODEL_PRICES` (a JSON object, read by `Settings.model_prices`) maps a model name, exactly as analyses record it, to `{"input": …, "output": …}` in USD per million tokens; the default prices `GEMINI_MODEL`'s default at 0.50 and 3.00, an estimate to be kept in line with Google's price list. The worker holds one `core.model_prices.PriceBook` in `AnalysisDeps` |
| Stored cost | when an analysis is stored (`services.analysis._store_outcome`), every reply's tokens are priced at its own model's price and summed (top-up calls included), rounded once to whole microdollars into `analyses.cost_microusd`, and the prices used go to `analyses.price_snapshot` (`{model: {"input", "output"}}`). A model missing from `MODEL_PRICES` leaves both null and logs its name once per worker process. Migration 0011 priced the succeeded and superseded rows of `gemini-3.8-flash` at 0.50 and 3.00 and left every other row null |
| HQ spend | `GET /api/hq/expenditure?from=&to=[&practice_id=]` (HQ only; `services.expenditure`): every analysis that consumed tokens (any status, failed and superseded included) whose `finished_at` falls on the UTC days from `from` to `to`, grouped by the note's practice and current provider: analyses, distinct notes, input and output tokens, cost in dollars to the cent, cost per note to four places, and the analyses whose cost is unknown, counted apart and never priced; the models without a price are listed. Practices and providers run from the highest cost; practices with no analyses in the range follow at zero, so every practice (or the one asked for) is listed. `/hq/spend` shows the totals, the practices with their plan's price per provider and month, each opening to its providers, with range presets (this month, last month, last 30 days, this year, all in UTC days) and a CSV of the provider rows |
| HQ overview | `tokens_last_24h`, `cost_last_24h_usd` and `unpriced_last_24h` count the analyses that consumed tokens and finished in the last 24 hours; `month` is the `expenditure` report from the first of the UTC month to today (`from`, `to`, `cost_usd`, `unpriced_analyses`), so Model cost this month opens `/hq/spend` on that range and shows the same total ([0058](decisions/0058-figures-open-their-records.md)) |

## Scanned pages

| Part | How |
|---|---|
| Reader | `adapters.ocr.PageReader` (`read_page(page_pdf) -> PageLines`: lines of `OcrWord`, each box in fractions of the page from its top left), built by `adapters.ocr_readers.build_page_reader` from `OCR_BACKEND`: `TextractPageReader` (`DetectDocumentText`, one page of at most 10,000,000 bytes a call, in `S3_REGION`; refused pages raise `OcrRefused`, outages and missing permission `OcrUnavailable`; only error codes are logged) or `FakePageReader` (refused in production) |
| Which pages | `adapters.pdf_pages.pdf_pages(pdf).without_text`: pages with under 100 characters of their own text (`MIN_TEXT_LAYER_CHARS`); each is cut out alone with `page_pdf(pdf, n)`; at most `OCR_PAGE_CAP` (20) a document, the rest counted as skipped, as are pages Textract refuses |
| When | the worker's `scanned page reading` job every 30 seconds: up to 20 notes, newest first, `ready`, `approved` or `exported` in a practice not closed, whose `notes.file_sha256` has no `ocr_runs` row, for at most two minutes; notes read before migration 0039 are caught up the same way. `services.scanned_pages.read_scanned_pages(db, store, reader, note_id)` holds the advisory lock `scanned page reading:<note>` on its own connection, reads the pages, stores the words (`services.page_words.words_file`) and adds the row. `OcrUnavailable` writes nothing and ends the pass; the note is tried again on the next one |
| Serving | `GET /api/notes/{id}/document/words` (note readers, `SightedReader`): `{state: waiting \| not_needed \| refused \| read, pages: [{page, lines}]}` for the current PDF; `opened scanned page text` in the access log when words are returned. `services.page_words.document_words(db, store, note)` serves any route that has checked access |

## Web client data

| Piece | How it works |
|---|---|
| Cache | `hooks/remoteCache.ts` keeps loaded values in memory for a few seconds to minutes: lookups (places, payers, providers) for five minutes, the review order of a lane for two minutes, a prefetched note for one minute. It is emptied when the session ends, and nothing is written to browser storage |
| Prefetch | while a note is open, the next note of the lane is loaded; Today loads the note its main button opens (a coder's or an admin's next note), and compliance the next case. A prefetch is an ordinary `GET /api/notes/{id}` and is written to the access log as `opened note` like any read |
| Decisions | a choice shows at once and is saved in order (`PUT /api/notes/{id}/decisions`); approval waits for the saves still running, and a failed save puts the last saved state back with the error. Accept all supported saves one request with a choice for each supported finding not yet decided |
| Findings list | `features/note-review/reviewList.ts` builds one list from the note view: blocking items (missing override reasons, billed codes Bodha could not confirm, items to decide again, a Critical audit risk while the note waits for compliance), changes by the size of `amount_change` (the estimate of the claim with the finding accepted minus with it turned down, `services.finding_impacts`), questions, risk adjustment, then audit risks, unattached wording and audit findings; supported findings fold into one group. `reviewView.ts` reads `?filter=` (all, changes, questions, risk, guidance), maps the old `?tab=` values to the nearest filter and opens History in a drawer for `?history=1` or `?tab=history` |
| After approval | the next note of the lane, or, when the lane is empty, the queue on the next lane with work that the role can work (`nextLane.ts`, from the lane counts of a fresh `GET /api/today`); a compliance decision made in a note goes to `/compliance` |
| Remembered filters | the queue lane, assignee and provider filters and the compliance segment are kept per user in local storage (ids and lane names, never the search text) and restored when the screen opens without filters |
| PDF view | note review's Visit note and a signed-in provider's Your note show the PDF by default (`bodha.noteView` in local storage keeps Text or PDF per device; `components/shared/note-pdf/` holds the view both use, [0097](decisions/0097-original-pdf-on-the-provider-note-page.md)). `components/shared/pdf-view/` wraps pdf.js (`pdfjs-dist`, loaded by `import()` only when the view opens): `usePdfDocument` downloads `GET /api/notes/{id}/document/file` with an abort signal (the Visit note panel keeps the bytes per note and text revision while the review is open, so switching views does not download again), opens it, reads each page's size and then its text runs on its own (a page that fails says so; the rest still show) and destroys the document when the view closes; `pdfMarks.placeMarks` runs the text view's matcher (`lib/highlight.markedRanges`) over the pages' joined text and turns each match into boxes on the pages, placing characters by their widths measured in the run's font; `PdfDocument` draws pages near the visible area at the device pixel ratio, releases far pages' pdf.js resources, and draws the boxes as buttons that open the finding card. When a page has under 100 characters of its own text, `usePdfDocument` fetches the words read from the scan (`GET /api/notes/{id}/document/words`, kept per note and text revision once read) and `scanText.withScanWords` gives that page runs built from them, so the same matcher places the quotes ([0096](decisions/0096-highlights-on-scanned-pdfs.md)). pdf.js loads its worker, decoders, standard fonts and CMaps from `/pdfjs/<version>/` on the app's own origin, copied from the package by `scripts/pdf-assets.mjs` before `next dev` and `next build`, with WebAssembly off ([0090](decisions/0090-original-pdf-in-note-review.md)) |
| Tour | `AppShell` (practice and HQ) mounts `TourHost`; `TOUR_VERSION` is 2 since the navigation of [0041](decisions/0041-streamlined-navigation-and-first-day.md). `GET /api/account/tours` (any signed-in user; the rows of their own realm's tour, cached for an hour and emptied at sign-out) decides whether this `TOUR_VERSION` is due, and then the tour opens; Skip or Done sends `PUT /api/account/tours/{tour}` `{version, outcome}` once (403 for the other realm's tour). Steps follow `navFor`, `canSearch` and `canDo`, so a role tours only what it can open (the access log step follows Insights when its tab is there); each area's page opens behind its step and the last step lights the account menu. A billing-only session gets no tour ([0039](decisions/0039-first-sign-in-tour.md)) |
| Appearance | the root layout reads the `bodha_appearance` cookie and renders `<html>` with `data-theme`, `data-text-size` and `data-motion` (none for System), so the first paint already has the person's theme, text size and motion; public pages use only that cookie and the system settings. Once signed in, `AppearanceSync` reads `GET /api/auth/appearance` (any session, also billing-only) and applies it; the Appearance panel on Account (practice) and Security (HQ) applies a choice at once, writes the cookie, and saves with `PUT /api/auth/appearance`, one request at a time with the latest choice ([0065](decisions/0065-appearance.md)) |
| Homes | `lib/roles.homeFor`: billers start on Ready to bill, compliance on Compliance, HQ on `/hq`, every other practice role on Today; a billing-only session on `/settings/plan`, or the organization's Plan for an organization admin who is not an admin of the practice; an organization-only session (role `organization`) on its first organization, and `canOpenPath` keeps it inside its organizations' pages ([0086](decisions/0086-organization-only-sign-in.md)) |
| Navigation | `components/shared/sidebar/navItems.ts` is the one list of sidebar entries: each has an area, may have `tabs` (each with its own area) and may be hidden for roles that can still open its pages (billers keep the review queue for notes they bill). `navFor(user)` keeps the entries and tabs `canReach` allows and points a tabbed entry at its first tab; `AreaTabs` draws the tab row in the `billing`, `insights` and `settings` layouts. Settings lives under `/settings/{setup,team,plan,security}`, remittances at `/billing/remittances`, quality and blind audits under `/insights/quality`, the access log at `/insights/access-log` (admins and compliance), usage timing at `/insights/usage` (admins) and the personal account at `/account`. The entries each role sees are in [DESIGN.md](DESIGN.md#navigation). An organization admin opens `/organizations/{id}` (Practices, Insights, Plan, Domains, Single sign-on) from the account menu; a billing-only session may open the organization's Plan (`lib/roles.canOpenPath`). `lib/routeRedirects.ts`, read by `next.config.ts`, sends the old addresses there with their query; `/security` sends admins to Settings, Security, compliance to the access log and everyone else to `/account` |
| Inbox count | the sidebar asks `GET /api/inbox/count` on each navigation and every two minutes while the page is visible (`components/shared/sidebar/inboxCount.ts`); the inbox screen reports its reads so the count follows at once |
| Drop anywhere | `AppShell` mounts a drop overlay for every role that can reach Upload notes, which is every staff role outside a billing-only session ([0064](decisions/0064-everyone-uploads.md); `components/shared/upload-drop`): files dropped on any practice page are handed to `/upload`, which previews and matches the PDFs |
| Usage timing | `UsageCapture` (practice layout only) counts key, pointer, wheel, scroll and touch inputs in memory and sends batches of at most 50 timing events to `POST /api/usage/events` every 30 seconds and with `keepalive` when the page is hidden; `useUsageTask` times note review, queue, upload and billing export, and `data-usage-step` areas name where a stall happened. Nothing is recorded for HQ or a billing-only session ([0045](decisions/0045-practice-measures-and-usage-timing.md)) |

## Calendar days

Each practice has a time zone (HQ sets it). Due dates (the end of the day of service plus the
turnaround), the addendum date, insights per day, the start of Today's three days of recent uploads, the access-log day and Today's week
(Monday to Monday, `week_bounds`) are all computed in that zone through `app/core/calendar.py`. Instants
are stored and sent in UTC.

## Lanes

`notes.lane` is the worklist, `notes.lane_reason` says why in a fixed vocabulary (`flagged`,
`levels_too_high`, `audit_risk`, `waiting_on_provider`, `code_changes`, `questions`, `matches`,
`returned`), and
`notes.headline` is the sentence people read. Screens sort and filter on the reason, never the
headline. The provider lane is shown as two views by reason, Questions to send (`questions`) and Waiting
on provider (`waiting_on_provider`): `GET /api/notes?lane=provider&reason=…` and `provider_reasons` (total and
due soon per reason) on the queue page and Today. A note opened from a view carries `lane` and `reason` in its
address, so next and previous stay inside that view.

How `services.routing.place` sends a note to Compliance and what a compliance decision does
([0043](decisions/0043-one-findings-list-and-returns.md)):

```mermaid
flowchart TD
    placed["Each placement: after a read, a decision or a flag"] --> flagged{"Flagged by a person?"}
    flagged -->|yes| compliance["Compliance lane, reason flagged"]
    flagged -->|no| automatic{"Critical audit risk, or the visit billed two or more levels too high?"}
    automatic -->|"yes, and compliance has not cleared it"| compliance2["Compliance lane, reason audit_risk or levels_too_high"]
    automatic -->|"no, or already cleared"| rest["Provider, returned, coder or approve lane"]
    compliance --> decide{"Decision by an admin or compliance, never the person who flagged it"}
    compliance2 --> decide
    decide -->|"Confirm, or Keep the billed level with a reason, signed"| approved["Approved: claim snapshot and seal"]
    decide -->|"Ask for addendum: questions sent, flag cleared"| provider["Provider lane, waiting on provider"]
    earlier["A note returned before 0102, when compliance could still return one"] --> returned["Coder lane, reason returned: findings to decide again"]
    returned --> again{"Every returned finding decided after returned_at?"}
    again -->|no| refused["Approve answers 409, and bulk approve refuses a returned note"]
    again -->|yes| cleared["Approve clears returned_at"]
    returned -->|"Flag again"| compliance
```

| Piece | Flow |
|---|---|
| Written questions | `POST /api/notes/{id}/ask` takes `questions` (Bodha's open questions by key, with edited wording) and `written` (up to five, each a text or `{text, quote}`); at least one of the two. `services.written_questions` trims each written text, refuses it under 3 or over 1000 characters, with payment words or any CPT, HCPCS or ICD-10-CM code pattern (`refuse_leading_wording`, also applied to a Bodha question whose wording was edited), refuses a quote not found in the note's current text, and keys it `written:` plus the first 12 hex of the SHA-256 of its lower-cased wording, so the repeat rule refuses the same question again on the note. A written question has the single option Other: the provider answers in their own words, the addendum states its topic then the answer, and query metrics leave it out of the agreed share ([0070](decisions/0070-written-questions-and-the-summary.md), [0082](decisions/0082-provider-requests-that-respect-the-provider.md)) |
| Ask for addendum from compliance | `POST /api/notes/{id}/ask` from an admin or compliance while the note is in the compliance lane (anyone else 409, the person who flagged it 403; outside that lane only admin, coder and cdi may ask). `services.compliance_queries` writes a `note_changes` flag row whose reason reads "Asked the provider for an addendum" when a flag is cleared, clears the flag, sets `compliance_cleared_by` and writes `compliance ask` to the access log; the request then places the note in the provider lane, waiting on the provider, and after the signed addendum Bodha reads it again and places it as usual ([0066](decisions/0066-ask-for-addendum-and-questions-first.md)) |
| Return to coder | Removed in [0102](decisions/0102-engineering-leftovers-of-6-december.md): `POST /api/notes/{id}/compliance` takes `confirm` or `keep` only (`approval.COMPLIANCE_DECISIONS`; `return` is 422). Returns stored before then keep working: the `note_returns` row (reason, note, flag it cleared, finding keys to decide again), the `returned` lane reason and headline Returned, the `compliance_returned` inbox items and the `returned to coder` access-log rows |
| After a return | approval answers 409 until each returned key still on the note has a decision recorded after `returned_at`, then clears `returned_at`; bulk approve refuses a returned note (409); a new flag clears `returned_at`. The note view sends `note.returned` (reason, note, by, at, item count), `decide_again` on each finding still to decide and `history.returns`; the audit package adds `returns.json` |
| Repeat questions | asking again what a request already asked with no new documentation since answers 409 "These questions were already sent on 27 Nov 2026; remind the provider instead", the day of the latest such request in the practice's time zone |

## Assignment, daily summary and search

| Piece | Flow |
|---|---|
| Assignment | `notes.assigned_to` names the person working a note. `POST /api/notes/assign` (`services.assignment.assign_notes`): an admin assigns any active user of the practice with a note-reading role, or nobody; a coder or CDI specialist takes an unassigned note or releases their own. Only open notes (`queued`, `reading`, `ready`, `failed`) take a change; approving, exporting or voiding clears nothing. Each change writes `assigned` (detail `to <name>` or `to nobody`) to `access_log` and a `note_changes` row with the previous and new assignee. `GET /api/notes?assigned=me\|none\|<user id>` filters the queue; rows carry `assigned_to` and `assignee_name` |
| Daily summary | `services.digests.send_due_digests(db, messenger, now)` runs from the worker every five minutes. A practice that is open (trial or active, plan not ended) is due once its local time is 07:00 or later and no `activity` row `digest sent` holds its local date; a per-practice advisory lock keeps two workers from both sending. Each active note reader gets one email: **Needs your help** first when `services.attention.items_for(role, counts)` finds something for their role (admins: notes waiting on providers more than 2 days (`worklists.long_wait_count`, linking to `/queue?lane=provider&reason=waiting_on_provider&long_wait=1`) and expired provider requests, unassigned notes due within 24 hours, samples to check per sampled group (`round_members.samples_to_check`, linking to `/queue?group=`), failed reads, compliance cases past due, new copied-text patterns, notes with signs of an outside AI tool, refused intake mail, failed EHR pulls, invites that expired before the person joined, unread payment, plan, rejected-claim and join notices; compliance: compliance cases past due, new copied-text patterns and notes with signs of an outside AI tool, [0100](decisions/0100-notes-from-outside-ai-tools.md)), then the counts (waiting by lane, due within 24 hours, assigned to them, and for admins the level correct share of the last 7 days `today_figures.level_share` when a visit level was read in them, so Monday's email is not empty) for people with `users.notify_digest`, and `{APP_URL}/today`, never a patient detail. Help is sent even with the summary off. People turn the summary off on their Account page (`GET`/`PUT /api/auth/preferences`). Decisions [0084](decisions/0084-morning-email-names-what-needs-help.md), [0098](decisions/0098-today-checks-and-least-certain-samples.md) |
| Today's checks | `GET /api/today/figures` (approvers; `services.today_figures`): for admins `level_correct_week` `{correct, read}` (notes not voided whose first reading finished in the practice's week, `calendar.week_bounds`, Monday to Monday, with a visit-level group, and how many are level correct) and `long_wait` (the count of `worklists.LONG_WAIT_VIEW`); for every approver `samples`, each sampled group whose sampling is on or that has samples waiting, with the sampled notes of open rounds that have no result. Other fields are null for coders and compliance ([0098](decisions/0098-today-checks-and-least-certain-samples.md)) |
| Release notes | `services.release_notes.send_release_notes` runs from the worker at start and hourly: each file in `backend/app/release_notes/` (first line the subject) is emailed once to every active HQ user under a transaction advisory lock named for the release and recorded as `release notes sent` ("release: sent of total"); a release with that record is never sent again ([0085](decisions/0085-release-notes-to-hq.md)) |
| Sort and views | `GET /api/notes?sort=due\|impact` (impact: the absolute `impact_cents`, largest first, unknown last), `overdue=true` (due time passed), `long_wait=true` (an open request first emailed more than 48 hours ago, `worklists.asked_and_open`, the same test the morning email and the escalation use) and `reason=`. `GET /api/queue-views` answers the built-in views of the caller's role (`services.queue_views.BUILTIN_BY_ROLE`: coder My work, CDI Questions to send, admin Unassigned and Overdue, compliance Flagged) and their saved views; `POST /api/queue-views` `{name, filters}` saves one (20 at most, names unique ignoring case, a provider of this practice only), `DELETE /api/queue-views/{id}` removes the caller's own. In the queue `x` selects the focused row (or the next one) and `a` opens Assign for the selection |
| Search | `GET /api/search?q=` (note readers, 2 to 100 characters) matches the practice's notes in every status by patient, file or provider name (`ILIKE`, wildcards escaped) or by a code on the latest billed or final code set (`code_forms` normalises `e119` to `E11.9`); 50 results, newest date of service first. The access log records `searched` with the count only |

## Provider requests

Asking the provider, from the questions to the signed addenda and the next read
([0005](decisions/0005-provider-addenda.md), [0040](decisions/0040-e-signatures-and-sealed-records.md),
[0082](decisions/0082-provider-requests-that-respect-the-provider.md)):

```mermaid
sequenceDiagram
    autonumber
    actor A as Coder, CDI, compliance or admin
    participant API
    participant DB as Postgres
    participant W as Worker
    participant Msg as Email or text
    actor P as Provider
    A->>API: Ask provider: Bodha's questions and written ones, non-leading, no code or money wording
    API->>DB: addendum request sent, notify_at now (holds the claim) or the next 09:00, note in Waiting on provider
    API->>Msg: held: one message now naming every unsent open request of the provider at the practice
    W->>Msg: from 09:00 practice time, one message a day per provider: new requests and reminders
    Msg-->>P: "{Practice} via Bodha Assure", counts, deadline, link with the token in the URL fragment
    P->>API: POST /api/respond/open: closed lines, or a provider token on a remembered device
    API->>Msg: one-time code to the email or phone on file
    P->>API: code, remember this device
    API-->>P: provider token for the provider, practice and link; device cookie
    P->>API: GET /api/respond: every open request at the practice, and the link's signed ones
    P->>API: PUT draft per request (autosave), preview of the late entry
    P->>API: POST /api/respond: answers of every request, edited wording, one signature
    API->>DB: per request: addendum from the answers, provider statement, signing event sealed with KMS
    API->>DB: notes queued with a new analysis, reason addendum, inbox item and email for the asker
    W->>DB: read again with the addendum and placed in a lane
```

| Piece | How it works |
|---|---|
| Sending | `addenda.create_request` and `ask_again` call `send_request`: a request that holds the claim gets `notify_at` now and `provider_messages.send_now` sends at once, under a per-provider advisory lock, one message naming every unsent open request of that provider at the practice and any cancelled one not yet mentioned; the others get the next 09:00 in the practice's time zone (`provider_mail.next_daily_send`). `provider_messages.send_due_messages(db, messenger, now)` runs from the worker every five minutes: in each open practice whose local time is 09:00 or later, each provider with open requests gets one message with the requests now due and a reminder for those last emailed before that local day; a failed send is logged and retried on the next pass. Level confirmations go the same way. Each message is a `provider_messages` row with the SHA-256 of a new link token and a `provider_message_requests` row per request (`asked`, `reminder`, `withdrawn`); `provider messaged` with the counts goes to `activity` |
| The message | `provider_mail` composes it, PHI-free: subject "3 visit notes need your answers - Sunrise SNF" (Reminder: before it for reminders), greeting by name, who asked with their role, how many notes and questions and about how many minutes, the earliest deadline in the practice's time zone, what happens, the button, how many requests were withdrawn, the practice's phone (Setup, practice details) or "reply to this email", and a footer after `--` that `adapters.mail_layout` draws small. The `MailSender` (`adapters.mail_headers`) makes From "{Practice} via Bodha Assure" on `MAIL_FROM`'s address and Reply-To the asker's email (no practice contact email exists). Texts: practice, count, deadline, link and "Reply STOP to opt out." |
| Links | A link is a message's token; a reminder adds a link and never replaces one. `POST /api/respond/open {token}` answers the practice and provider names, the open request count, a closed line per request of the link (`answered` at `answered_at`, `cancelled` at `cancelled_at`, `expired` at `expires_at`) and whether a code may be asked for (an open or answered request on the link); the first open of each request sets `link_opened_at` and writes `opened request link`. Codes live on the message (five tries, ten minutes, five codes an hour per provider) |
| Sessions | `POST /api/respond/verify {token, code, remember_device}` writes `verified code` per open request (setting `verified_at`) and issues a provider token (`sub` provider, `prc` practice, `lnk` message, `ath` the moment of the code or device check; `PROVIDER_SESSION_MINUTES`, 120); `POST /api/respond/renew` issues a fresh one while the old is valid, which the page does after saving a draft at most every ten minutes, never past 12 hours after `ath` (401, then a new code or the remembered device). A code check locks the message row, so attempts sent at once still count toward the five. With `remember_device` a `provider_devices` row is written and an HttpOnly, SameSite=Lax cookie `bodha_provider_device` on `/api/respond` (`PROVIDER_DEVICE_DAYS`, 30) carries its token; `open` with a live, unrevoked device of the same provider and practice returns a provider token at once (`verified by remembered device`); `POST /api/respond/device/forget` revokes it and clears the cookie (`forgot this device`) |
| The provider page | `GET /api/respond` lists the open requests of the provider at the practice and the answered requests of the link, each with patient, date of service, place, the asker, the note texts, the questions, the draft and its preview, and writes `opened addendum request` per note. `PUT /api/respond/requests/{id}/draft` keeps the answers and edited wording in `addendum_drafts` (`saved draft answers` once) and answers the preview; `GET /api/respond/requests/{id}/document` signs the PDF link |
| Signing the set | `POST /api/respond` `{items: [{request_id, answers, wording}], confirmed, attestation, signature_id, remember_signature}`: `provider_signing.sign_set` checks each request is open and in the session, validates the answers, uses one signature, and per request builds `Late entry by {name, credential} on {signed day} for the visit of {date of service}:` and one statement per question (`addendum_text`: the topic, then the provider's answer, one full stop), keeps it as `built_text`, stores the provider's wording instead when they edited it (`edited addendum wording`), records the statement, seals a signing event, adds the note text revision, queues the read, tells the asker in the Inbox and deletes the draft. After the commit each asker with `notify_request_updates` gets one email per provider with a link and no patient details (`request_updates`) |
| Asker's controls | The note's requests carry `expires_at`, `extended`, `scheduled_at` (not yet emailed), `emailed_at`, `reminders`, `last_reminded_at`, `remind_after`, `opened_at`, `verified_at`, `cancelled_at`, `sent_by` (none when Bodha sent it) and `asked_by` (the person it answers to: its sender, or for a request Bodha sent, the sender of the request it follows). `POST /api/notes/{id}/remind {extend, request_id}` and `POST /api/notes/{id}/cancel-request {request_id}` act on the named open request (the oldest when none is named); remind sends a reminder now (with any unsent requests) at most once per 24 hours since the last message (409 with the times), and with `extend` moves the deadline 48 hours once (`extended_at`). `POST /api/notes/remind {note_ids}` (at most 200) reminds each note's oldest open request under the same 24-hour rule, one message per provider for all of that provider's notes, and answers `{reminded, skipped}` ([0093](decisions/0093-provider-answers-round-agreement-and-remind-all.md)). `POST /api/notes/{id}/ask-again {request_id}` sends an expired request's questions as a new request. Remind and cancel take `REQUEST_MANAGERS`; compliance may act only on the requests it asked for (`compliance_queries.refuse_request_manager`, through `request_askers.asker_of`). Cancelling sets `cancelled_at`; the next message to the provider says it was withdrawn |
| Expiry | `reminders.expire_requests(db, messenger)` marks requests past their deadline `expired`, places the note, tells the asker in the Inbox and, after the commit, by email |

### Providers who sign in

A provider invited from Settings, Providers signs in like any member, with the role `provider`
([0089](decisions/0089-provider-accounts.md)):

| Piece | How it works |
|---|---|
| Invite | `POST /api/providers/{id}/sign-in` (admins): `provider_accounts.invite_provider` enrols the account for the provider's email as `provider` with `provider_id` and sends the team invite; 409 when the email already signs in to the practice. `.../sign-in/resend` while pending, `DELETE .../sign-in` ends it; making the provider inactive or removing it ends it too. `GET /api/providers` carries each provider's `sign_in`, and for admins `sign_in_email`, the account's email when it is not the row's (`provider_accounts.other_sign_in_emails`, compared case-insensitively) |
| Identity | `core.deps.provider_account` turns a session whose membership is `provider` into a `ProviderActor` (`via` `account`, no link), so `provider_session`, `provider_signing`, `level_changes`, attestations and sealing serve both flows. An account's requests are the open ones and the signed ones still being read; opening a note page sets `link_opened_at` and `verified_at` |
| My notes | `GET /api/my-notes` (Needs you, Waiting, Done this month, written as `listed my notes`), `GET /api/my-notes/notes/{note_id}` (the request cards of one note, a level request with its rows from `provider_levels.level_rows`), `GET /api/my-notes/notes/{note_id}/document/file` (the note's PDF for the page's PDF view, only while that note page has something to show, written as `opened PDF`), and the draft, document, signature, sign and level-change routes of the link under `/api/my-notes`; the handlers of both flows live in `api/provider_replies.py` |
| Messages | `provider_messages.deliver_plan` sends a provider with an active account the nudge (`provider_mail.nudge_*`: the count, the practice and Sign in to Bodha Assure to `/my-notes`), records the message with `via` `account` and no token, and puts `provider_requests` ("N notes need you") in the account's inbox when new requests went out |
| Records | the access-log rows of an account say "signed in to Bodha Assure"; `provider_attestations.via` keeps how each statement was signed and `user_id` which login signed it; seats and plan user counts leave providers out (`memberships.SEAT_HOLDING`) |

Links, reminders and codes go by email or text (`services.provider_channels`). Texts are offered only
while `Settings.can_send_texts` holds, which screens read from the signed-in `practice.can_send_texts`;
otherwise asking by text answers 409 and a stored text preference is sent by email, or refused with 422
when the provider has no email ([0030](decisions/0030-texts-only-when-set-up.md)).

Decisions: [0015](decisions/0015-assignment-digests-and-provider-switch.md),
[0082](decisions/0082-provider-requests-that-respect-the-provider.md).

## Security

Access tokens live in memory and carry a version, the active practice and the role in it; a password
set or a two-step reset bumps the version and revokes refresh sessions, and every request re-reads the
membership, so a block or removal in one practice ends access there at once and a role change answers
401 until the client refreshes. Refresh tokens rotate on every use,
are stored hashed, and expire after 7 days unused (`SESSION_IDLE_MINUTES`) or 30 days in all (`REFRESH_TOKEN_DAYS`); the browser signs out after the practice's chosen inactivity, 15 minutes to 7 days (7 days by default and for HQ; [0063](decisions/0063-longer-sign-in.md)); each answer to a request of an upload being sent or a page one being read counts as use (`WORKING_EVENT`, [0101](decisions/0101-large-uploads.md)). Two-step verification (TOTP) is required for HQ and
for the roles each practice chooses (admins, compliance and providers by default, `practices.mfa_roles`). The sign-in hand-off to two-step lasts 5 minutes, or 15 while two-step is being set up; each sign-in attempt carries its own `attempt` value, and `core.security.mfa_setup_secret` derives the setup secret from that hand-off, so reopening the setup step shows the same QR code and a new sign-in a new one ([0087](decisions/0087-wider-screens-and-quicker-setup.md)). Every route states the roles it accepts; every practice query
filters by the caller's practice. Route guards name staff roles (`core.roles.STAFF_ROLES` and narrower groups); a provider account reaches only its notes, its inbox and its own account ([0089](decisions/0089-provider-accounts.md)). Provider link sessions are a separate token type for one provider at one practice and the link they came from, valid two hours and renewed while the provider works, for at most 12 hours after the code.

```mermaid
flowchart TD
    host{"Which host?"} -->|"admin.bodhaai.co: the hq realm"| hq["HQ accounts only"]
    host -->|"www.bodhaai.co: the practice realm"| practice["Practice accounts only"]
    hq --> email["Email on the sign-in page"]
    practice --> email
    email --> sso{"POST /api/auth/sso: does the email's domain use single sign-on?"}
    sso -->|required| saml["SAML: start, identity provider, ACS checks the pinned certificates and the assertion"]
    sso -->|"optional or none"| methods["Password, or Google, Microsoft or Yahoo over OpenID Connect with PKCE"]
    sso -->|"required, break-glass admin"| methods
    saml --> policy["services.auth.sign_in_user"]
    methods --> policy
    policy --> landing{"Landing practice open? ensure_practice_open"}
    landing -->|"practice not trial or active"| refused["Refused"]
    landing -->|"plan ended, not an admin of the practice or of its organization"| refused
    landing -->|"no practice opens, but an admin of an active organization"| orgonly["Organization-only session: the organization's pages, never a practice's records"]
    orgonly --> twostep
    landing -->|"open, or plan ended for an admin"| twostep{"Two-step needed? HQ, an organization-only session, a break-glass sign-in, the person's own choice, or the role is in the practice's mfa_roles"}
    twostep -->|"yes, unless the identity provider asserted two-step"| code["Six-digit code, or a recovery code"]
    twostep -->|no| session["Session: 15-minute access token in memory, refresh cookie rotated on each use"]
    code --> session
    session --> limits["Refresh refused after 7 days unused or 30 days in all. The browser signs out after the practice's inactivity choice, 15 minutes to 7 days, 7 days for HQ"]
    session --> billing{"Plan ended?"}
    billing -->|yes| billingonly["Billing-only session: /api/auth/me, devices, recovery codes and the plan routes. Organization admins land on the organization's plan"]
    billing -->|no| work["Every route its role allows, in the session's practice"]
```

| Piece | How it works |
|---|---|
| Hosts and realms | with `ADMIN_URL` set, HQ lives on its own host ([0033](decisions/0033-hq-on-its-own-host.md)). `core.realms.request_site` reads the request's host (the `Host` header, or `X-Forwarded-Host` when `Host` is not one of the two configured hosts and the peer is in `FORWARDED_ALLOW_IPS`, which is how the web server's `/api` rewrite arrives) and answers a `Site`: the `ADMIN_URL` host serves the `hq` realm, every other host the `practice` realm on `APP_URL`; with `ADMIN_URL` empty one site on `APP_URL` serves both. Login, the two-step steps, refresh, forgot and set password, the sign-in services and every authenticated request accept only users of the site's realms (`session_actor` answers 401 otherwise), so the same email or the same Google, Microsoft or Yahoo subject reaches a different account on each host. Self sign-up exists only where the `practice` realm is served. Emailed links use `ADMIN_URL` for HQ users and `APP_URL` for practice users (`core.realms.realm_url`). Session cookies carry no `Domain`, so each host keeps its own. With `ADMIN_URL` empty both realms share one account space, as before: creating an account refuses an email either realm uses, and an email that matches two accounts signs in to neither |
| Sign-in policy | `services.auth.sign_in_user` is the one place that decides, after a password or a Google identity, whether two-step is needed (`mfa_enabled`, HQ, or the membership role in the landing practice's `mfa_roles`, `core.deps.needs_two_step`) or a session starts. Sign-in lands on `users.last_practice_id` when it is still allowed, else on the oldest active membership whose practice allows the session (`services.memberships.landing_access`), else, for an admin of an active organization, on an organization-only session ([0086](decisions/0086-organization-only-sign-in.md)): no practice in the token (`prc` empty, `rol` `organization`), checked again on every request, two-step always required, and every practice route refused because `Actor.role` is empty. Each session start writes a `signed_in` auth event (shown as `signed in` in that practice's `access_log`, or in `activity` for HQ with the address), with the method |
| Memberships | `services/memberships.py` and `services/team.py` ([0037](decisions/0037-multi-practice-membership.md)). `core.deps.practice_access(db, user, practice_id)` is the one check of a session's practice: an `active`, not ended membership and an open practice; `Actor.membership` and `Actor.role` carry it. Team (`/api/team`, admins) lists the practice's live memberships; inviting an email with a practice account adds a membership and emails "You've been added", a new email gets the set-password invite. Every path that invites or creates an account (team, provider sign-in, HQ's admin appointment, organization admins and people, the HQ team, self sign-up by email or a sign-in service, joining by email domain, a first single sign-on sign-in, HQ adding a practice with its admin) takes `account_lookup.hold_email`, a transaction lock on the normalised email, before it looks the account up, so a second request for the same email at the same moment waits and then answers as it would a moment later (409 when the person is already there, or the existing-account path) instead of failing on the unique email. The email lock comes after a provider row or a join request row the request holds and before any practice or organization row lock; a single sign-on sign-in takes it before the practice row it locks for the seat count ([0102](decisions/0102-engineering-leftovers-of-6-december.md)); `PATCH /api/team/{user_id}` changes role or blocks, `DELETE` removes (`ended_at`), each ending the person's sessions in that practice only and writing the access log; resetting two-step of someone in another practice too is refused (409). Demoting, blocking, removing or leaving the last `active` admin is refused (409) under a lock on the practice's active admin rows. Seats count live `invited` and `active` memberships. `POST /api/auth/practice {practice_id}` switches (403 for a practice the person is not an active member of; the setup challenge when the practice needs two-step the person lacks), rotating the refresh token; `POST /api/auth/practices` creates a trial practice with the caller as admin and switches into it; `POST /api/auth/practices/{id}/leave` ends the caller's membership. `user.practices` lists the active memberships for the sidebar switcher, the account menu and the account page |
| Auth events | `services/auth_events.record_auth_event(db, kind, user, AuthEventFacts)` writes `auth_events` and shows the event where people look: HQ accounts in `activity`, practice accounts in the access log of the practice named, or of every practice the person belongs to. Recorded: failed sign-ins (password, unknown email, two-step or recovery code, refused sign-in service, refused single sign-on with its reason), sign-ins, passwords set from an invite or reset link, two-step on and off, recovery codes replaced and used, sign-outs, ended sessions, practice switches, and single sign-on changes and tests |
| Single sign-on (SAML) | [0061](decisions/0061-saml-single-sign-on.md). Practice admins (`/api/practice/sso`) and organization admins (`/api/organizations/{id}/sso`) set up a connection (`POST`), read metadata from an upload or an https URL (`POST .../metadata`, `adapters/saml_fetch.py` refuses private hosts and redirects), save a version (`PUT`: entity ID, HTTP-Redirect sign-in URL, up to four pinned certificates, verified claim ids of the same owner, attributes, new people and their non-admin role, required with break-glass admins who have a password and two-step, the `AuthnContextClassRef` that counts as two-step), test (`POST .../test` then `.../test-result`) and turn it off (`DELETE`). Public: `POST /api/auth/sso {email}` tells the sign-in page `none`, `optional` or `required`; `GET /api/auth/saml/{id}/metadata` is the service provider metadata; `GET .../start` redirects to the identity provider with the `bodha_saml` cookie (SameSite=None, path `/api/auth/saml/{id}`); `POST .../acs` verifies (`adapters/saml_response.py`), consumes the assertion, bounces an unsolicited response to a fresh start, then signs in through `sign_in_user` (or straight to a session with `idp_two_step` when the configured context was asserted) and redirects to `/sign-in#signed_in`, `#mfa=…` or `#error=<reason>&provider=sso` (`sso_failed`, `sso_expired`, `sso_domain`, `no_account`, `no_seat`, `no_practice`, `blocked`, `plan_ended`, `rate_limited`). `services.sso_policy` applies required mode to password sign-in, the sign-in services, forgot and set password, sign-up and invitations, except break-glass admins, who always get two-step |
| Practice open | `core.deps.ensure_practice_open(db, user, role, practice)` refuses a practice that is not `trial` or `active` (401), and, once `renews_on` is before today in the practice time zone, every role but the admins (`PLAN_MANAGERS`) and the admins of the practice's organization (`pays_for`, checked only once the plan has ended; [0057](decisions/0057-organization-admins-keep-billing-access.md)), 403 "This practice's plan ended on …"; login, the two-step step, refresh, the sign-in services and every authenticated request call it. HQ users are not affected. An admin of a practice whose plan ended gets a billing-only session, derived on each request: `session_actor` sets `Actor.billing_only_since`, `current_actor` (behind every `require`) refuses it with the same 403, and only `/api/auth/me`, the signed-in devices and recovery codes routes and the `/api/plan` routes (`require_for_billing`) accept it ([0028](decisions/0028-subscription-billing.md#billing-only-access-after-the-plan-ends)) |
| Forgot password | `POST /api/auth/forgot` counts the attempt, answers 204 at once, and only then (a background task with its own database session) looks the email up; an active or invited account of the site's realm gets a single-use `reset` token valid for one hour as `{APP_URL}/set-password#<token>` (`{ADMIN_URL}` for HQ users). Admins send the same email from Team. Setting the password ends every session and then signs in like a password sign-in (`services.auth.set_password` returns `sign_in_user`'s answer), so the page opens the app or, when the role needs it, two-step setup |
| Sign-in services | server-side OpenID Connect with PKCE for Google, Microsoft and Yahoo: one client (`adapters/oidc.py`) driven by a registry (`adapters/oidc_providers.py`: discovery address, scopes `openid email profile`, settings, algorithms, issuer rule, email-trust rule). `/api/auth/{provider}/start` sends the redirect URI `{site}/api/auth/{provider}/callback` of the host the flow started on and keeps state, nonce, the PKCE verifier and that site in a signed ten-minute cookie (`bodha_oidc`, httpOnly, Secure, SameSite=Lax, path `/api/auth/{provider}`); the callback checks the state, the provider and the site, exchanges the code with the same redirect URI, verifies the ID token (signature against the provider's published keys, audience, expiry, nonce, the provider's issuer rule and its verified-email rule; Microsoft's issuer must name the token's own tenant and its email counts only with `xms_edov` or a personal account), finds the account by email in the site's realms, binds the subject in `user_identities` on first use and requires the same subject afterwards, then applies the sign-in policy and redirects to the site's `/sign-in#signed_in`, `#mfa=<token>&setup=<0\|1>` or `#error=<reason>&provider=<name>` (`no_account` only when self sign-up is off or the site is the admin host, `unverified_email`, `mismatch`, `blocked`, `plan_ended`, `rate_limited`, `failed`). With no account and self sign-up on it goes to sign-up instead (next row). A service is on only when its client id and secret are set; `GET /api/auth/providers` lists those and the sign-up options |
| Self sign-up | `services/signup.py` ([0026](decisions/0026-self-serve-sign-up.md)); an email whose domain a practice has verified and opened is offered that practice instead (Organizations and email domains, below). Email: `POST /api/signup` counts the attempt (5 per address, 3 per email per hour), checks the agreement and the time zone, answers 204, then in a background task with its own session either sends an existing account an email to sign in and add the practice (`/sign-in?next=/practices/new`, where `POST /api/auth/practices` creates it for the signed-in person) or creates the practice and an `invited` admin and sends the set-password invite, so the answer never shows whether an email is registered. Provider: the callback sets `bodha_signup` (signed, 30 minutes, httpOnly, Secure, SameSite=Lax, path `/api/signup`, never in the URL) with provider, subject, email and name and redirects to `/sign-up/practice`; `GET /api/signup/identity` reads it (401 when missing or expired) and `POST /api/signup/identity` creates the practice and an `active` admin bound to the subject (for an email that already has a practice account, that account, signed in through the service, becomes the new practice's admin; `?intent=signup` on the start sends even a known account to this form), clears the cookie and answers like sign-in (admins get the two-step setup challenge). A cookie makes one practice: sent again once that account has a practice it signed up for through the same service since the cookie was issued, it answers 409 "this sign-up is already complete; sign in" ([0102](decisions/0102-engineering-leftovers-of-6-december.md)). Either way the practice is `trial` with `TRIAL_SEATS` seats until today plus `TRIAL_DAYS` in its time zone, `practices.signup` records the acceptance, and HQ activity gets `practice signed up`. With `SELF_SIGNUP_ENABLED=false` the routes answer 404; in production the API refuses to start with self sign-up on and no `BAA_URL` or `TERMS_URL` |
| EHR keys | each practice's EHR private key is stored as `v1:<Fernet token>` with `EHR_KEY_ENCRYPTION_KEY`, opened only by the API to sign a test and by the worker to pull, never answered, logged or written to the access log; requests to EHRs go only through `adapters.guarded_http` (public https addresses, verified TLS, same-origin links) |
| Two-step secrets | stored as `v1:<Fernet token>` with `MFA_ENCRYPTION_KEY`; a secret without the prefix is a legacy plain value, accepted and re-saved encrypted after its first good code. `users.mfa_last_step` holds the last accepted 30-second step and a code is accepted only for a newer step |
| Recovery codes | ten single-use codes (`xxxx-xxxx-xxxx-xxxx`, about 79 bits each) made when two-step setup completes and returned once; stored as SHA-256 hashes in `recovery_codes`. `POST /api/auth/mfa/recover` uses one in place of the six digits; `POST /api/auth/recovery-codes` replaces them after a current six-digit code; an admin's two-step reset deletes them |
| Content Security Policy | `src/proxy.ts` sends `lib/contentSecurityPolicy.ts` with a new nonce on every page ([0029](decisions/0029-nonce-content-security-policy.md)) and on the pdf.js files under `/pdfjs/`, so the PDF worker runs under the same policy. `worker-src 'self'` (no `blob:`) lets note review start that worker; production allows neither eval nor WebAssembly, and pdf.js runs with `useWasm: false`, so its worker imports the JavaScript JBIG2 and JPEG 2000 decoders from `/pdfjs/<version>/wasm/` instead ([0090](decisions/0090-original-pdf-in-note-review.md)). `scripts/pdf-assets.json` lists the files copied there; `pdfAssets.test.ts` checks it against the decoders the shipped worker names and the adapter's paths, and the web image's build fails when the worker file is missing ([0102](decisions/0102-engineering-leftovers-of-6-december.md)). API answers carry `Cache-Control: no-store` unless the route already sends a value that forbids storing (the PDF bytes send `no-store, private`) |
| Rate limits | `services.rate_limits.hit(db, rule, key)` stores one `rate_events` row per attempt (bucket, SHA-256 of the key, time) under a per-key advisory lock, so every API process shares the count; it deletes the key's expired rows and purges rows older than the longest window (`FOR UPDATE SKIP LOCKED`). Over the limit is a 429 "Too many attempts. Try again in N minutes." |
| Signed-in devices | `GET /api/auth/sessions` lists the caller's live refresh sessions (the refresh cookie marks the current one); signing one out, or every other one, revokes them and bumps the token version so their access tokens stop at once while this device refreshes silently |

## Plans and billing

Decision: [0028](decisions/0028-subscription-billing.md).

The plan screen's `standing` (`services.subscriptions.standing_of`) and what moves it. Only verified
webhooks change a subscription; HQ changes plans and renewals of practices without one:

```mermaid
stateDiagram-v2
    [*] --> trial: self sign-up, or HQ adds a trial practice
    trial --> active: checkout, verified webhook
    trial --> managed: HQ sets a paid plan, the status follows the plan
    trial --> ended: trial end date passes
    managed --> active: checkout
    managed --> ended: HQ renewal date passes
    active --> past_due: payment failed, access until BILLING_GRACE_DAYS later
    past_due --> active: payment recovered
    past_due --> canceled: retries exhausted
    active --> canceling: Cancel at period end
    canceling --> canceled: period ends
    canceled --> active: new checkout
    ended --> active: checkout from the billing-only session
    note right of ended: Once renews_on is before today, whatever the standing, only practice admins and admins of the paying organization sign in, as a billing-only session
    note left of managed: A combined practice answers its organization's standing and is never checked out on its own
```

| Piece | How it works |
|---|---|
| Catalog | `services/plans.py`: `CATALOG` (trial: 5 users and 2 providers; per_chart and enterprise: no limits). `GET /api/plans` (public) lists the plans, the tiers on offer (Complete alone) with their rate per chart, checks and whether they ask providers (`service_tiers.tier_catalog`), and the processors offered (Stripe when configured) ([0074](decisions/0074-per-chart-billing.md), [0095](decisions/0095-two-plans.md)) |
| Limits | `services/plan_limits.py`: users are capped by the plan, and also by `practices.seats` while no subscription is live; active providers by the plan. Invite, unblock, provider add or reactivation and CSV import answer 409 `the Trial plan allows up to 2 active providers` (or users), or `all seats are in use` |
| Checks from HQ | `PUT /api/hq/practices/{id}/checks` `{checks}` (HQ only; 409 for a closed practice) applies the same rules as the practice's own `PUT /api/practice/checks` (`practice_setup.checked_checks`: every check named, risk adjustment needs diagnoses, nothing outside the tier) and records `practice checks changed` with each check switched as a change. The HQ practice page carries `checks`, `entitled_checks` and `check_tiers` (`service_tiers.entitlement_view`, which the session also uses), and its Plan & renewal tab shows the shared `ChecksEditor` ([0077](decisions/0077-hq-switches-practice-checks.md)) |
| Service tiers | `PUT /api/hq/practices/{id}/service-tier` `{tier, rate_cents}` (HQ only; `complete` or `coding`, rate 0 to 10000 cents or null; Enterprise is `complete` with a rate) records `service tier changed`. Coding is answered 409 unless the practice is already on it (`refuse_unoffered_tier`), so no tier is ever lowered and the stored checks stay as they were. `PUT /api/practice/checks` answers 403 for a check outside the tier; the analysis reads only the checks the tier includes; `services.service_tiers.refuse_provider_query` refuses feedback for providers (questions to providers) on Coding. The session's practice carries `service_tier`, `entitled_checks`, `check_tiers` and `can_ask_providers`. The HQ practice page and `GET /api/plan` carry `service`: tier, rate, tier rate, whether the rate was arranged, `enterprise` (`is_enterprise`: Complete at an arranged rate), this month (practice time zone), charts read (notes whose first successful read finished in the month) and the amount: each chart recorded for billing at the rate recorded when it was read, any other chart (a trial's, for one) at the current rate (`service_tiers.month_charts`) ([0071](decisions/0071-service-tiers.md), [0095](decisions/0095-two-plans.md)); a paying practice is charged that way ([0074](decisions/0074-per-chart-billing.md)) |
| Plan screen | `GET /api/plan` (admins, also in a billing-only session): plan, `standing` (`trial`, `active`, `past_due`, `canceling`, `canceled`, `ended` when the plan ended with no subscription to explain it, `managed`), `renews_on`, trial days left, users and active providers against their limits, and the subscription (`managed_by` `portal` for Stripe; `cancel` for PayPal, whose cancel Bodha keeps and applies after the last month's charge), and `service` |
| Checkout | `POST /api/plan/checkout` `{tier}` (admins; 409 while a subscription is live, for a combined practice, for a tier not on offer that the practice is not on, or for another tier than the one HQ arranged a rate for; a Coding practice may check out Coding or Complete and the Plan page offers both, Coding selected): Stripe Checkout in subscription mode with the metered price of the tier found by lookup key (`bodha_chart_<tier>`, or `bodha_chart_<tier>_<cents>c` for an arranged rate, created on first use with its own meter under the tier's product), no quantity, the admin's email or the known customer, `client_reference_id` and metadata `practice_id` and `tier`, promotion codes; returns to `{APP_URL}/settings/plan?checkout=done` or `=cancelled`. Answers `{url}`; writes `checkout started` |
| Tier change | `PUT /api/plan/tier` `{tier}` (admins of a practice paying itself with a live subscription and no arranged rate, to a tier on offer; otherwise 409; in practice a Coding practice moving to Complete): adds the new tier's price to the subscription (`cover_price`; items are never removed mid-period, so charts already reported keep their rate) and applies the tier with `service_tiers.adopt_tier`, writing `service tier chosen`. A webhook that makes a subscription live applies the `tier` chosen at checkout the same way when it is on offer, never a retired one |
| Charts | `services/chart_usage.py`: when a note's first successful read is stored and the practice (or its organization) has a live subscription, one `chart_usages` row (append-only, one per note) keeps the tier, rate and read time. The worker sends each unsent chart every five minutes: it makes sure the subscription carries the chart's price, then sends a meter event (`event_name` the price's lookup key, `identifier` `chart-<note id>`, timestamp the read time, payload customer id and value 1) and writes a `chart_usage_sends` row: `sent`, `failed` (retried on the next run, given up after 10) or `skipped` (no live subscription by then). The adapter never uses a price whose amount is not the chart's rate and never adds a second item for a meter the subscription already bills; it answers either case as `PriceNotReady`, and the chart then waits: no row is written, it does not count toward giving up, it is tried again on the next run, and that practice's other charts at that price are passed over for the rest of the run so the charts behind them still go. A chart recorded at a tier's listed rate that the tier no longer lists (Complete at 75 cents) cannot wait for its price: that refusal is a `failed` row (`RETIRED_RATE`) and counts. Each run logs `chart reads reported` (logger `bodha.billing`) with the counts `sent`, `failed`, `skipped`, `waiting` and `unsent`, as a warning when a chart waited or failed ([0095](decisions/0095-two-plans.md)). Trials and practices without a subscription are never recorded. Migration 0030 renamed the plans `essentials` and `professional` to `per_chart`, dropped `subscriptions.quantity` and added both tables to the practice purge. Charts of a practice paying through PayPal are recorded with `processor` `paypal` and never sent as meter events |
| PayPal | ([0076](decisions/0076-paypal-charged-monthly-from-a-saved-account.md)) Checkout with `provider` `paypal` creates a Vault setup token (usage `UNSCHEDULED_POSTPAID`) whose return address carries a state Bodha signed for the practice or organization and tier (three hours); `POST /api/plan/paypal/confirm` (and `/api/organizations/{id}/plan/paypal/confirm`) checks the state against the signed-in owner, turns the setup token into a payment token and opens the subscription Bodha keeps itself (`subscription_id` the payment token, status `active`, `current_period_end` the start of the next month in the practice's zone, UTC for an organization). Every hour `services/paypal_charges.charge_due_periods` takes each live PayPal subscription whose period has ended: per paying practice it gathers the PayPal charts read before the period end and not yet charged into one charge (rates summed), charges the saved account through the Orders API (`PayPal-Request-Id` `bodha-<charge>-<n>`, n rising only after a decline, so a retry after no answer cannot charge twice) and records the attempt; when every practice's charge is completed (or there were no charts) the period moves to the next month, or the subscription ends and the saved account is removed when a cancel was asked. A decline is retried after a day; the third makes the subscription past due. Webhooks (signature verified by PayPal) end the subscription when the payer removes the saved account and settle a pending capture |
| Manage | `POST /api/plan/portal` (Stripe Billing Portal session) and `POST /api/plan/cancel` (Stripe `cancel_at_period_end`); neither changes stored state |
| Webhooks | `POST /api/billing-webhooks/stripe` (no session; any other processor answers 404): verify the signature (400 otherwise), record the event in `billing_events` (a repeat answers 204 and does nothing), fetch the subscription from the processor and apply it (`services/subscription_events.py`; a subscription without a price per chart is logged and ignored; a Stripe price counts as one per chart by a `bodha_chart_` lookup key or, once its key has moved, by its `tier` metadata on a metered price or one marked `app` `bodha-assure`): live states make the practice `active` on the `per_chart` plan with `renews_on` = the period end (or the grace end while past due); a canceled or expired subscription that was live keeps access to its period end; webhooks never lift a block. Writes `subscription changed` |
| HQ | practices rows carry `billing_provider`, `billing_status`, `billing_interval`, `organization_id`, `organization_name`, `combined_billing`; while a subscription is live HQ cannot change plan or renewal (409), and the practice cannot be closed; a combined practice's plan and renewal follow its organization (409) and it cannot be closed while combined |
| Combined billing | `services/organization_billing.py` and `organization_plan.py` ([0044](decisions/0044-organizations-and-domain-join.md)): a combined practice carries its organization's plan and renewal (`follow_organization`, again on every change); `plan_limits.governing_subscription(db, practice)` is the organization's subscription for a combined practice; `GET /api/organizations/{id}/plan` (standing, renewal, active providers, each combined practice's usage against its limits), `POST .../plan/checkout` (no body: one price per chart for each tier and rate among the combined practices; Stripe metadata `organization_id`), `/portal`, `/cancel`, all accepting a billing-only session; webhooks naming an organization update its row and every combined practice; `GET /api/plan` of a combined practice answers the organization's standing and `organization`, and its checkout is refused (409) |
| Web | `/settings/plan` (Settings, Plan, admins), the trial and past-due banner at the top of every admin screen (hidden for the day when dismissed, a local-storage date), and the public `/pricing` page, rendered per request on the server from `GET /api/plans` (fetched at `BACKEND_URL`, kept an hour in the Next.js data cache) with Product and Offer JSON-LD, falling back to the browser fetch when the API cannot be reached ([0031](decisions/0031-pricing-rendered-on-the-server.md)); the landing page's pricing teaser reads the catalog the same way ([0034](decisions/0034-sample-review-and-pricing-teaser.md)). While `user.billing_only` is true (the plan ended; the standing does not decide it), `SessionGate` sends every practice page to `/settings/plan`, or an organization admin who is not an admin of the practice to `/organizations/{id}/plan` ([0057](decisions/0057-organization-admins-keep-billing-access.md)) (`lib/roles.ts`: `homeFor`, `canOpenPath`, `canReach`, `canSearch`), the sidebar shows only Settings with its Plan tab and an account menu holding sign out, search is off, and the plan page says the plan has ended; after `?checkout=done` the screen renews the session every four seconds, up to five times, until it is full again |

## Defensibility

Three read-only checks back the claim a practice bills, the copied-text index finds passages
pasted across notes and repeat visits with an unchanged plan, and each read looks for signs the note was drafted
in an outside AI tool. None of them writes a review record; each read
is written to `access_log`.

| Piece | How it works |
|---|---|
| Audit defense packet | `GET /api/notes/{id}/defense-packet` (note readers, practice scope through `note_for`). `services.defense_packet` gathers the note, provider, place, billed and final code sets (the derived claim while not approved), the Medicare national estimate, the E/M finding (MDM elements and justification, or documented time), every change-kind suggestion whose latest choice is accept, keep or add with its reasoning, override reason and verbatim evidence, the code-set checks (ICD-10-CM release for the date of service, CMS fee schedule code list, CMS-HCC V28 when the risk summary exists), every provider request with its answers and the signed addendum labelled as an amendment with its signing time, the decision history (decisions and code-set revisions with their reasons, and the note's decision actions in `access_log`: `defense_packet.HISTORY_ACTIONS`, among them each step of a visit-level request and the provider's answer, the sample check and a round approval) and every analysis run with model and prompt version. `services.defense_records` adds the note text, the suggestions not followed with their reasons, the suggestions of earlier runs, flag and compliance reasons, the approved claim snapshots, exports, provider statements (each answer in words, `defense_record_layout.ANSWER_WORDS`, which the certificates read too) and comments (laid out by `services.defense_record_layout`). `services.defense_layout` turns that into blocks and `adapters/pdf_writer.py` renders them with reportlab (Helvetica). The cover shows the patient's initials only; the file name is `bodha-defense-packet-<date of service>-<note id prefix>.pdf`. Writes `downloaded defense packet` |
| Same-provider day | `GET /api/notes/{id}/day` (note readers) and `GET /api/compliance/days?from=&to=` (compliance; default the last 30 days, at most 92). `services.day_checks` loads the provider's notes for the date of service, the documented minutes from the current analysis (`report.em.time_minutes`), the visit code (`services.visit_levels`: the final code set once approved, otherwise the latest billed set) and the passages each note shares with the others (`services.shared_passages`). Flags: total time over 16 hours, a pair of notes that share a passage cluster that is not a template or approved (similarity is the share of both notes' passage words in shared clusters; time statements left out), a family whose share of its two highest levels is more than 15 points above the CMS share for the provider's specialty (all specialties when it does not map) with five or more visits in the family (`services.day_rules`), and two visits for one patient (`admission_same_day`, `visit_same_day`, `codes/same_day.py`). Writes `opened provider day` or `listed provider days` |
| Copied text | Indexed when a note is read (How a note flows, step 3). `GET /api/compliance/copied-text?month=` (compliance) lists by provider each cluster that crossed a threshold, is not a template and is not approved, and that the provider used for three patients or three visits of one patient from the practice's copied-text window before the month through its end, one of them in the month (`services.copied_text_report`), with `window_days`; each provider also carries `outside_ai_notes`, the month's notes (not voided) whose current reading holds the `outside_ai` finding, and a provider with only those is listed too; writes `listed copied text`. `GET /api/compliance/copied-text/{cluster}?provider_id=` returns the passage cut from the earliest note's stored text and the provider's notes with it, and writes `opened copied text`; `POST .../{cluster}/template` approves the cluster as a template (activity `approved copied text template`). `GET /api/insights/providers` counts each provider's visits in a pattern as `copied_text`. `services.copied_text.count_new_patterns` (clusters first flagged since a time) serves the morning email and `is_templated_time` the E/M engine. `python -m app.scripts.backfill_passages` indexes existing notes |
| Repeat visits | Checked when a note is read and when its billed codes are edited (How a note flows, step 3). `services.repeat_visits` reads the note's `passage_notes` row, then the same practice, provider and patient key's rows within the longest window ending on its date of service, voided notes left out (index `ix_passage_notes_patient`), their latest billed code sets (`code_sets.latest_codes_for`) and the assessment-and-plan `passages` of the note and the previous visit. A window of D days is the date of service and the D − 1 days before it. Providers whose specialty the practice lists are skipped. The pure `repeat_signal` and `same_plan` hold the rules |
| Outside AI tools | Checked when a note is read (How a note flows, step 3). `services.outside_ai.read_draft_signs(pages, metadata)` is pure: `CHATBOTS` (each tool's addresses, names and page-title names), the header and footer lines of each page (first and last two lines, and any line shaped like a browser print header or footer), the PDF Title, Producer and Creator, and the weak signs with their thresholds; `outside_ai_finding` builds the one `outside_ai` risk. `services.outside_ai_report.outside_ai_notes` lists a month's notes whose current reading holds it (the unique `suggestions (analysis_id, key)` index per note) for Copied text, and `count_new_outside_ai` the notes first raised since a time for the morning email ([0100](decisions/0100-notes-from-outside-ai-tools.md)) |
| E/M level mix | `GET /api/insights/em-mix?days=` (insight readers; 7, 14, 30 or 90 days of dates of service). `services.em_mix` counts each provider's visit codes per benchmarked family and compares the shares with the CMS CY 2025 *E/M Codes by Specialty* file (`codes/em_benchmarks.py`, checksummed manifest) for the provider's specialty. A level is an outlier when its share differs by more than 15 points with at least 10 visits in the family; a family is also an outlier when a chi-square goodness-of-fit test (`core/chi_square.py`, levels pooled until each expected count is at least 5) gives p < 0.01 with at least 30 visits. The lean is higher or lower by the mean level. A specialty that does not map to the CMS list has no benchmark |

Decisions: [0018](decisions/0018-defensibility-features.md), [0083](decisions/0083-copied-text-across-notes.md), [0091](decisions/0091-repeat-visit-windows.md), [0099](decisions/0099-copied-text-window-follows-repeat-visits.md), [0100](decisions/0100-notes-from-outside-ai-tools.md).

## Review audit trail

Who departed from Bodha and why, what was approved and exported, what a provider was shown, and the
discussion behind it, each as its own record. Every route below is scoped to the caller's practice.

| Piece | How it works |
|---|---|
| Override reasons | `services.override_reasons.departs_from_bodha(finding, choice)`: keep or skip on a lower, raise, replace, add or remove of a visit level, diagnosis, procedure or modifier, or keep on an ask or review finding naming a billed code. Reasons: `documentation`, `payer_policy`, `provider_answer`, `coding_guideline`, `clinical_context`, `other` (needs a note; notes up to 500 characters). `PUT /api/notes/{id}/decisions` takes `reasons` per key (422 for a choice that follows Bodha); `PUT .../billed-codes` and `PUT .../pointers` require `reason`. Each finding in the note view carries `departing_choices`, `override` and `override_needed`. `services.approval.approve` answers 409 while any departing latest decision has no reason. Writes `override reason` (key, choice, reason, note) |
| Approved claim snapshot | `services.claim_snapshots.write_snapshot` after the final code set, from approval, compliance approval and auto-approval. Pointers are resolved with `claim_pointers.resolved_pointers` (NCCI add-on primaries for the date of service). The `approved` access entry names the snapshot revision. History lists them (`history.snapshots`) |
| Exports | `services.claim_exports`: `export_csv` (claims CSV, also the download-again path) and `export_claim_lines` read `claim_snapshots.latest_snapshots`, store the bytes with `ObjectStore.put` under `claim_export_key`, and write `claim_exports` with one `claim_export_items` row per note. `GET /api/billing/exports` (billers, 50 per page) lists them; `GET /api/billing/exports/{id}/file` returns the stored bytes after checking their SHA-256 (409 on a mismatch) and writes `downloaded stored export`. History lists a note's exports; billers download from there or from Billing, Exported |
| Level confirmation | `PUT /api/practice/review-settings` (admins) and `review` in `GET /api/practice/setup`; the session's practice carries the two switches. On approval `services.level_changes.level_request` compares the E/M code of the snapshot's original billed codes (`claim_snapshots.original_billed`, so a coder's billed-code edit never hides a change) and final codes; when they differ it reads the direction from the visit-level finding when that finding speaks of the original billed code (`raise`, `add` and a swap that pays more are higher, `lower` and other swaps lower), else from the E/M ladder, and, when that direction's switch is on, creates a held `level_change` request whose question carries `direction` and `addendum_used`. A provider with no usable email or phone (`provider_channels.reachable_channel`) is not asked: a lower level goes on with `provider not asked: no contact on file` in the access log, a higher one is refused. A single approval sends the provider link at once; a round approval sends one message per provider after its page. `GET /api/respond` adds `level_change` (`billed`, `approved`, `shown`, `direction`, `answers`). `POST /api/respond/level-change` takes `accept` or `addendum` for a lower level (only `accept` once the note had an addendum) and `approve` or `keep` for a higher one, stores the statement, and for `addendum` or `keep` reopens the approved note (`services.level_followups`) and tells the approver; `keep` also records a `keep` decision on the visit level by the provider (`decisions.actor_role` `provider`, `actor_id` the provider's account or none), so approving again bills the billed level unless a coder accepts the higher one again; `addendum` also sends the visit level's gap questions as a held questions request sent by Bodha: `sent_by` empty and `follows_request_id` the level request (migration 0042, check `ck_addendum_requests_one_sender`: exactly one of the two), so the records, the defense packet ("Bodha, after the request from ...") and the provider's card ("Requested by Bodha") no longer name the coder as its sender, while answers, expiry, Inbox notices, update emails and the reply-to still go to the person who sent the level request ([0103](decisions/0103-small-items-of-6-december.md)). Only an open level request holds a claim (`claim_holds.UNCONFIRMED_STATUSES`); migration 0037 holds the open level requests made before 0035. On expiry (`reminders.expire_requests`), cancellation (`level_followups.cancel_open_request`, also used when a practice is closed) a lower level is released and a higher one reopens the note ([0088](decisions/0088-colour-groups-sampling-and-provider-level-steps.md)) |
| Provider statements | `services.attestations.record_attestation` from `addenda.answer` and the level answer: wording (`ADDENDUM_ATTESTATION` or `LEVEL_ATTESTATION`, refused with 409 when the page echoes other wording), the note text revision ids, the text, answer, comment, address and device. `POST /api/respond/verify` writes `verified code` or `code not accepted` as provider access with address and device, never the code |
| Sampled approval | `routing.level_group` and `routing.is_sampleable` set `notes.level_group` and `notes.sampleable` on placement (a note with a copied-text, repeat-visit or outside-AI audit risk is never sampleable); a note whose coder departed from Bodha (`override_reasons.agrees_with_bodha`), whose billed codes were edited (`code_sets.codes_edited`), whose provider kept the level, or whose reading is closed (`round_members.reading_closed`: missed, skipped or in an ended round) is not sampleable. `GET /api/rounds/{group}` (practice roles) answers the waiting count, share, open round (with `next_page`, how many the next click approves) and `ended` (the group's last round ended); `POST /api/rounds {level_group}`, `POST /api/rounds/{id}/samples/{note_id} {result}` (`agreed` or `changed`, the value the round note stores) and `POST /api/rounds/{id}/approve` take approvers. `services.review_rounds.draw_round` (and `daily_rounds.draw_daily_rounds`, from the worker every 5 minutes, between 07:00 and 08:00 practice time, once a day per group when sampling is on, no round is open and at least 5 notes wait, with no drawer and `review round drawn` ending `drawn automatically`) samples `round_sampling.sample_size` (the share, at least 5) with `stratified_sample` by billed visit code plus risk picks (each top visit level, each provider with fewer than 20 settled notes) and least-certain picks (`level_doubt`: the notes not yet sampled ranked by the signs of doubt in their visit-level finding, answers that differ, quotes dropped, a level on the fewest elements, ties by the round's seed, up to `doubt_cap`, a fifth of the random sample rounded up and at most 5; [0098](decisions/0098-today-checks-and-least-certain-samples.md)), assigns samples to coders (`round_members.assign_samples`, skipping notes locked by someone else) and records `review round drawn`. `round_members.advance` makes a round approvable at the pass mark over the checked samples, widens it once or ends it; `leave_if_moved` (placement) and `on_approved` (approval) lock the round, load the note's membership afresh and release a note that moved, was read again or was approved alone. A sampled note leaves with `changed` only when its coder departed from Bodha, otherwise without a result and another note of the round takes its place; approving a sampled note alone checks it. Locks run note, then round: a round step never waits on a note row. `round_approval.approve_round` takes the next 200 live notes; each is locked, then its round, and is approved through `approval.approve_in_round` (accepting the raise first for billed-lower rounds when the practice asks providers) or, when it is no longer ready, sampleable, of the same reading or its provider cannot be reached, released as `skipped`; the round is approved when no note is left, providers asked get one message each, and the statement says the approver checked the sample only when they checked one. `approval.approve_many` and auto approval leave out round notes and closed readings. Note detail carries `sample` for a sampled note and `provider.reachable`; queue rows, Today and `GET /api/notes?group=` carry the group `GET /api/quality/rounds?from=&to=` (compliance and admins; `services.round_agreement`, read only) counts per group the rounds drawn in those days, their samples checked, right and not right, with the agreement and its Wilson interval ([0093](decisions/0093-provider-answers-round-agreement-and-remind-all.md)). |
| Comments | `GET /api/notes/{id}/comments?removed=` (note readers; removed ones for admins and compliance), `POST /api/notes/{id}/comments` `{finding_key?, body, mentions}`, `POST /api/comments/{id}/remove` (author or admin; 409 the second time), `GET /api/comments/people` (active members who can open notes). A mention emails `Mentioned at {practice}` with a link to the note's History. Writes `commented`, `mentioned`, `removed comment`, `read comments` |
| Audit package | `POST /api/notes/{id}/audit-package` (admins, compliance): `services.audit_package` zips the defense packet and `audit_package_files.note_files` (PDF revisions and any Word originals next to them found with `ObjectStore.exists`, text revisions, analyses with raw replies, suggestions, decisions, code sets, snapshots, provider requests without token hashes, statements, signing events, returns to the coder, exports, comments, the note's access-log rows) with `manifest.json` (path, SHA-256, bytes per file), stores it under `audit_package_key` and writes `audit_packages` and `downloaded audit package`. An export file is included only when the export held this note alone |
| Append-only | migration 0012 adds a trigger refusing UPDATE on `approved_claims`, `claim_exports`, `claim_export_items`, `provider_attestations`, `review_comments`, `review_comment_removals` and `audit_packages` |

Decision: [0036](decisions/0036-review-audit-trail.md).

## Signatures and sealed records

Each approval, compliance decision, provider statement and sign-up agreement carries the signer's
signature and is sealed so anyone can check later that the stored records still match what was signed.

| Piece | How it works |
|---|---|
| Capture | `GET /api/signature`, `POST /api/signature/drafts` `{source, typed_name, image}` (a PNG data URL) and `POST /api/signature/drafts/{id}/adopt`, for admins, coders, CDI and compliance; `POST /api/respond/signature/drafts` for a provider session. `services.signatures.capture` reads the PNG (`signature_images`), decodes it (`pdf_writer.image_size`), checks drawn and uploaded images with `ai.signature_check` through the `ImageModel` the API builds (`adapters.image_models`), stores it by id and writes `signatures`; 20 drafts an hour per owner. The web pieces are in `components/shared/signature` (pad, typed and photo inputs, the two-step setup and its dialog) |
| Signing | `services.approval.approve`, bulk approve and compliance confirm or keep need the approver's adopted signature (409 `signature_required` otherwise) and call `sealing.seal_snapshot` after the snapshot; `addenda.answer` and `level_changes.answer_level_change` take `signature_id` or the remembered signature and call `sealing.seal_attestation` after the statement; self sign-up calls `sealing.seal_agreement`. The client's `useSignatureGate` opens the capture on `signature_required` and repeats the request |
| Envelope | `services.signature_envelope`: canonical JSON of the facts (`envelope_of`), SHA-256, verification codes; `sealed_records` builds the canonical source record of each event type and its SHA-256 |
| Seal | `adapters.seal_keys.RecordSigner`, built once by `adapters.record_signers.build_record_signer`: `KmsRecordSigner` (`SIGNING_KEY_ID`, `Sign` with `ECDSA_SHA_256` over the digest, public keys cached per key) or, outside production without a key, `DevelopmentRecordSigner` |
| Verify | `GET /api/verify/{code}` (no sign-in, 30 a quarter hour per address): `seal_verification.verify_code` recomputes the record SHA-256, re-hashes the stored signature image, rebuilds the envelope and checks the seal; it answers `valid`, the `problems` and non-PHI facts. The page is `/verify?code=` |
| Certificates | `certificates.note_certificates` and `certificate_layout`: one "Certificate of review" per signing event, appended to the defense packet and stored as `certificates/{code}.pdf` in the audit package with `signing-events.json` |

Decision: [0040](decisions/0040-e-signatures-and-sealed-records.md).

## Claim edits

Advisory checks on the claim a note bills. They change no suggestion and no lane; each read is
written to `access_log`.

| Piece | How it works |
|---|---|
| NCCI edits | `codes/ncci.py` loads the vendored CMS Medicare NCCI practitioner tables (`ncci_practitioner.meta.json`, checksummed): PTP edits (column 1, column 2, effective and deletion dates, modifier indicator), add-on code edits, and one MUE table per quarter, serving dates of service 2025-10-01 to 2027-03-31 (2027 Q1, v330r0). An edit applies from its effective date through its deletion date (the CMS deletion date is the last day in effect); indicator 9 rows never applied and are not kept. `claim_edits(codes, service_date)` returns each PTP pair billed together with whether a modifier may bypass it and which one does (a pair with an E/M code: only 24, 25 or 57 on the E/M line, so 20610-RT with a visit lacking 25 stays an edit; a pair of procedures: 59, XE, XP, XS, XU, 27, 58, 78, 79, 91 on either line, or anatomic modifiers on both lines naming different sites; [0052](decisions/0052-ncci-bypass-by-relationship.md)), each type 1 add-on billed without any of its primaries, and each code whose units exceed the MUE of the quarter of the date of service (MAI 1 per line, MAI 2 and 3 summed over the lines). Dates outside the loaded quarters raise `NcciUnavailable`. The PTP table stays one sorted text block searched by bisection (about 42 MB, loaded on first use) |
| Payer rules | `codes/payer_rules.py`: `payer_flags(claim, payer_type, place_code, service_date)` applies the rules of the payer's plan type (`medicare`, `medicare_advantage`, `medicaid`, `commercial`) and family (`cigna`, read from the payer name) and returns advisory flags with a severity (`denial`, `risk`, `reminder`); `prolonged_medicare` flags 99417 or 99418 on a Medicare (denial) or Medicare Advantage (risk) claim; Medicare also has `split_shared_place`, `acp_without_33`, `hospice_modifiers_together` and, from 2027, `same_day_procedure_reduction`. `codes/claim_rules.py` holds the rules of any payer: `prolonged_without_visit`, `family_place`, `tcm_visit_billed` and `tcm_place`. `codes/nursing_stays.repeated_initial_visit(codes, place_code, service_date, history, specialty=, mdm=)` flags an initial nursing-facility visit (99304-99306 at POS 31, 32, 54 or 56, or by telehealth at POS 02 or 10) when the history holds an earlier one by the same specialty in a stay that no discharge (99315, 99316), hospital visit or 70 days without a facility visit has ended: `initial_visit_repeated`, `risk`, with `earlier` and the subsequent code to bill (`suggested`). `codes/same_day.py` flags an initial facility visit and another visit by one practitioner on one date (`admission_same_day`) and two visits by one practitioner or specialty (`visit_same_day`, with `others`); `codes/icd_conventions.py` a manifestation code listed first and Excludes1 pairs ([0080](decisions/0080-coding-rule-fixes.md)) |
| Claim checks | `GET /api/notes/{id}/claim-checks` (note readers): the current claim (`review_actions.current_claim`), its NCCI edits (empty, with `ncci.covers` false, outside the loaded quarters) and the payer flags for `notes.payer` (an id from the practice payer list); without a payer there are no plan flags. The rules of any payer, the stay and same-day rules and the ICD-10-CM conventions are added with or without a payer: `claim_checks.stay_history` reads the practice's other notes up to the date of service (from the date of service only, unless the claim has an initial facility visit) for the same patient (`remittance_matching.same_person` on the names, and the same date of birth when both notes have one) with each note's visit code (`visit_levels.visit_codes`) and its provider's specialty. Writes `checked claim edits` |
| Payer after the read | `PUT /api/notes/{id}/payer` (admins, coders, billers) changes `notes.payer` with a `note_changes` row, as before, and never reads the note again. The note view's `analysis.payer_changed` (`payers.payer_changed`) is true when the payer guidance the read used (Medicare, Medicare Advantage or any other plan, with the family, or none; the analysis context's `payer`) differs from the note's payer now. Then a ready note offers Read again with this payer: `POST /api/notes/{id}/retry` (admins and coders) queues an analysis with reason `payer` and writes `read again with payer`; for a ready note whose guidance did not change it answers 409 ([0059](decisions/0059-payer-known-when-the-note-is-read.md)) |
| Claim lines | `POST /api/billing/claim-lines` `{note_ids?, format: json or csv}` (billers): 837P-ready lines for approved notes not yet exported, from the latest approved claim snapshot: date and place of service, rendering NPI and taxonomy, billing NPI (the provider's own NPI when billing as an individual, otherwise the group NPI from provider details), diagnoses A to L without the period (more than 12 is refused), and per procedure line the code, up to four modifiers, units and its diagnosis pointers as letters (below). CSV cells go through `billing.safe_cell`. The notes are marked exported and the download is recorded as a claim export with its stored file (Review audit trail). Writes `built claim lines`. This is the billing screen's one export action, CSV by default or JSON, unchanged by the 837P path (with a clearinghouse set it sits beside Send claims and Download 837P as a secondary button; Clearinghouse claims, below); the claims CSV route (`POST /api/billing/export`) stays for API clients and the screen no longer offers it |
| Diagnosis pointers | `GET /api/notes/{id}/pointers` (note readers; writes `opened diagnosis pointers`) lists the claim's diagnoses with their letters A to L and each procedure line with its pointers and whether the coder chose them (`stored`): the current claim, or the final code set once approved. `PUT /api/notes/{id}/pointers` `{lines: [{code, pointers}]}` (deciders, ready notes; writes `linked diagnoses`) takes up to four distinct ICD-10-CM codes on the claim per procedure code on the claim, in order; an empty list returns the line to the default. Each line becomes a `decisions` row (`pointers:<code>:<diagnoses>`, choice `accept`); `review_actions.current_claim` puts the latest on its line and drops a diagnosis that has left the claim, and approval writes them into the final code set. Default for a line without one: an add-on (NCCI add-on table for the date of service, `claim_lines.add_on_primaries`) carries its primary's pointers, every other line points to the first four diagnoses, a manifestation code never first (`claim_lines.line_pointers`). In note review each procedure chip in the claim bar shows its letters and opens the pointer editor |
| Refresh | `python tools/fetch_ncci.py --quarter <YYYYQn> --ptp-version <vNNNr0> --serves-from <date>` downloads the CMS zips (or reads them from `--sources`), checks every row, and writes the artefacts and the manifest with the SHA-256 of each zip, source file and artefact |

Decision: [0019](decisions/0019-ncci-edits-and-payer-rules.md).

## Remittance

Billers upload the payer's 835 (electronic remittance advice) and Bodha ties each paid line back to
the note it billed.

| Piece | How it works |
|---|---|
| Upload | `POST /api/remittances` (billers, multipart `file`). The raw file is stored at `practices/{practice}/remittances/{id}.835` and its SHA-256 on every payment row; a file whose checksum matches an earlier upload of the practice is refused whatever its name (409 `this file was already uploaded on {day} as {name}`, the practice-local day of the first upload). The check runs under a per-practice advisory lock, after payments stored without a checksum are given theirs from their stored file. Writes `uploaded remittance` |
| Parser | `services/x12.py` reads the envelope strictly: the separators from the fixed-width ISA, ISA/IEA, GS/GE and ST/SE nesting, control numbers and counts. `services/remittance_835.py` reads BPR, TRN, DTM*405, N1*PR (and REF*2U), CLP, NM1*QC, DTM*232/472, SVC and CAS, and refuses a service line that does not balance (SVC02 − CAS = SVC03) or a payment that does not (Σ CLP04 − Σ PLB = BPR02). Errors are 422 with the segment named |
| Codes | per X12, SVC01 is the code the payer adjudicated and SVC06 the code submitted when it differs: billed = SVC06 or SVC01, paid = SVC01 |
| Matching | CLP01 is matched to a note id (the export carries it; a prefix of at least 8 characters, as payers may truncate to 20, when unique) and must agree with the date of service; otherwise patient name tokens (order and initials ignored) + date of service + billed CPT in the latest final (else billed) code set, when exactly one note fits |
| Status | `remittance_outcomes.line_outcome`: `denied` (CLP02 = 4, or nothing paid and nothing left to the patient), `downcoded` (paid a lower level of the same E/M family, or CO-150 / CO-152), `paid_as_billed`, `matched` (shown as Other: a different code, a reversal); a line with no note is `unmatched` |
| Appeal by | for denied and downcoded lines: payment date (BPR16, else DTM*405) + the window for the plan type. The plan type is Medicare for CLP06 MA/MB, Medicaid for MC, otherwise the practice payer list's type for the payer id or name, otherwise commercial. Windows default to Medicare 120 days (redetermination), Medicare Advantage 60 and 180 for the rest; admins change them with `PUT /api/remittances/appeal-days`. A line stores its plan type and the date is computed whenever lines are read (`remittance_outcomes.line_appeal_by`: list, detail and letter), so a change of window moves every date at once; a line stored before plan types keeps its stored `appeal_by` |
| Appeal letter | `GET /api/remittances/lines/{id}/appeal` re-reads the stored file for the member id and payer claim number and returns plain text (`services/appeal_letters.py`: redetermination for Medicare, reconsideration otherwise) with `defense_packet` = `/api/notes/{note}/defense-packet`. Writes `drafted appeal` |
| Screen | `/billing/remittances` (Billing, Remittances; billers): files with status counts and the first appeal-by date, the selected file's lines with filters (downcoded, denied, unmatched), and the letter with copy, download and the defense packet. Viewing lines writes `viewed remittance` |

## Clearinghouse claims (837P)

Billers send approved claims straight to the practice's own clearinghouse as ASC X12 005010X222A1
files, beside the claim lines CSV, which is unchanged ([0051](decisions/0051-clearinghouse-837p.md)).

| Piece | How it works |
|---|---|
| Connection | `services.clearinghouse_settings` (`GET`, `PUT`, `DELETE /api/practice/clearinghouse`, admins). SFTP needs a user name, a password or an unencrypted OpenSSH or PEM private key (`adapters.sftp.check_private_key`), both folders and the host key. The password or key is sealed with `CLEARINGHOUSE_ENCRYPTION_KEY` (`core.secret_box.SecretBox`, Fernet, `v1:` prefix, comma-separated keys rotate) and never returned: the view says `secret_saved`. Saving again without one keeps the sealed value while host, port, user name and sign-in kind stay the same. `POST .../host-key {host, port}` reads the server's key as `SHA256:...` for the admin to compare and save; every later session refuses a different key. `POST .../test` lists both folders. Both are rate-limited (20 an hour per practice) and logged; a portal connection holds the interchange ids only |
| Link | `adapters.sftp.ParamikoLink` (paramiko): resolves the host and refuses any address that is not public internet (private, loopback, link-local, carrier-grade NAT), connects to the resolved address with `CLEARINGHOUSE_TIMEOUT_SECONDS`, checks the pinned host key before authenticating, and maps failures to `LinkRefused` (503) with a fixed message. Tests replace it with a fake on `app.state.file_link` |
| Readiness | `services.claim_readiness.missing_items` (pure) lists, per approved claim, what keeps it from going out: `connection`, `practice.*` (legal name, tax id, address, city, state, ZIP+4, phone, billing contact; `practice.npi` when billing as a group without a group NPI), `provider.npi`, `provider.name`, `payer` (none on the note, or inactive), `payer.id`, `payer.filing`, `details`, `codes` (the snapshot cannot form a claim) and `charge:<code>`. Billing's list carries it in each row's `claim` with `status` `missing` or `ready`, and the practice's `clearinghouse` (name, transport, usage) |
| Claim details | `GET`/`PUT /api/notes/{id}/claim-details` (billers, approved or exported notes; writes `opened claim details` and `saved claim details` with no detail). The first read suggests the patient name as read, the birth date and sex the note holds, and every field of the latest confirmed details of another claim with the same name and birth date in the practice (`source` `earlier_claim`); names are never split from the note, because a file name puts the last name first and a page label does not. Billers may now set a note's payer (`PUT /api/notes/{id}/payer`) |
| Building | `services.claim_submissions` takes the approved, unexported, unheld notes whose latest submission is none, failed or rejected, locking them, keeps those with nothing missing (named notes must all be ready), and builds each claim from the latest `approved_claims` snapshot through `claim_lines.build_claim` (`services.claim_assembly`): CLM01 is the first 20 characters of the note id in capitals, so an 835's CLP01 matches the note as before; frequency 1; place of service from the note; diagnoses as ABK then ABF; lines with up to four modifiers, the charge times units, numbered pointers and the date of service. The billing provider is the practice (legal name, group NPI, EIN, taxonomy, address) or, for a provider billing as an individual, the provider; a group claim names the provider as rendering provider with their taxonomy. One subscriber level per claim and a patient level when the patient is not the subscriber |
| Writer and checks | `services.x12_writer` (separators `* : ^ ~`, basic character set, amounts without trailing zeros) and `services.claim_837.write_837p` (pure) write ISA/GS/ST to SE/GE/IEA with one control number per file from a per-sender advisory lock: ISA13 nine digits, GS06, ST02 at least four. `services.claim_837_check.problems_837p` reads the text back with `services.x12` and checks the envelope, counts, hierarchy, required segments and elements, NPI check digits, EIN, ZIP, state, dates, code shapes, pointers and that CLM02 is the sum of the lines; a file that fails is never stored or sent |
| Sending | `POST /api/billing/claim-submissions {note_ids?}` (billers): the file is stored at `practices/{practice}/claim-files/{submission}.x12` with its SHA-256 and the submission committed, then uploaded as `bodha-837p-{control}.txt` to the claim folder. Delivered: a `delivered` row, the notes marked exported, `sent claims to the clearinghouse`. Failed: a `failed` row with the error, the notes stay ready, `claims did not reach the clearinghouse`, 503. A file with no delivery row after ten minutes counts as failed |
| Download | `POST /api/billing/claim-file {note_ids?}` (billers) builds and records the same file for a practice that uploads to a portal (or any practice), writes a `downloaded` delivery, marks the notes exported and returns it as `bodha-837p-{control}.txt`. `GET /api/billing/claim-submissions` lists files with delivery outcome and acknowledgment counts; `GET .../{id}/file` returns the stored bytes after checking their SHA-256 |
| Responses | the worker's `services.ack_polling.poll_acknowledgments` (every ten minutes, one worker at a time) lists each current SFTP connection's response folder, skips files older than the connection by more than a day and names already fetched (by SHA-256 of the name), downloads at most 50 in one session and hands each to `services.claim_acks.ingest_ack_file`; billers may also upload one (`POST /api/billing/acknowledgments`, 999 or 277CA only). The file is stored as received; identical bytes become a `duplicate` row. A 999 (`services.ack_999`) links by AK102 to the submission with that control number and sender; a 277CA (`services.ack_277`) links by the receiver level's TRN02 (BHT03) and each claim by TRN02 (CLM01). Outcomes come from IK5/AK9 and from STC category codes (A0, A1, A2, A5 accepted; A3, A4, A6, A7, A8, E0, E3, E4 or action U rejected; others pending). Reasons are the error descriptions from the 999 tables or the category, status code and the payer's message |
| Status and resend | `services.claim_status.state_of` (pure) for a note's latest item: `sending`, `failed`, `rejected` (any rejecting acknowledgment of its file or claim), `accepted` (the latest claim-level acknowledgment accepts), else `sent`. A rejection returns the note to approved and unexported when that item is still its latest, so it reappears in Ready to bill with the reason, can be reopened and corrected, and is sent again as a new file; billers are told in the inbox (`claim_rejected`). The worker writes `received a clearinghouse response` and `claim rejected by the clearinghouse` (with the note) to the access log as `Bodha (clearinghouse)` |
| Screens | Settings, Setup, Clearinghouse holds the connection (Read host key, Save, Test connection, Remove); Payments holds the charge schedule (add, change, remove, import CSV); Practice details marks its optional fields. On Billing, a practice with a clearinghouse sees a Claim column (status with the first reason or what is missing), Details on each row for claim details and the payer, Send claims (SFTP) and Download 837P, the claim files with their acknowledgments and Upload response |
| PHI | patient and subscriber facts live only in `claim_details` and the stored files; keys, remote and download names carry ids and control numbers, log lines carry practice ids and counts, and inbox payloads carry the source and a claim count |

## Organizations and email domains

Decision: [0044](decisions/0044-organizations-and-domain-join.md).

```mermaid
erDiagram
    organizations |o--o{ practices : "groups locations"
    organizations ||--o{ organization_memberships : "has admins"
    users ||--o{ organization_memberships : administers
    users ||--o{ practice_memberships : "holds a role in"
    practices ||--o{ practice_memberships : "has members"
    users ||--o{ user_identities : "sign-in service subjects"
    practices ||--o{ domain_claims : "people join this practice"
    organizations |o--o{ domain_claims : "claimed for the organization"
    domain_claims ||--o{ domain_join_requests : "requests and automatic joins"
    practices |o--o| subscriptions : "own subscription"
    organizations |o--o| subscriptions : "combined subscription"
    practices |o--o{ sso_connections : "single sign-on"
    organizations |o--o{ sso_connections : "single sign-on"
    sso_connections ||--|{ sso_versions : "saved configurations"
    organizations {
        string status "active, closed, purged"
        string plan "copied to combined practices"
    }
    practices {
        string status "trial, active, ended, blocked, closed, purged"
        boolean combined_billing "the organization pays"
    }
    practice_memberships {
        string role "admin, coder, cdi, compliance, biller, viewer, provider"
        string provider_id "only for provider"
        string status "invited, active, blocked"
    }
    organization_memberships {
        string role "admin"
    }
    domain_claims {
        string verified_via "dns, email"
        string join_mode "off, request, auto"
        string join_role "never admin when auto"
    }
    users {
        string realm "hq or practice"
    }
```

| Piece | How it works |
|---|---|
| Organization admins | `organization_memberships` rows, added and removed by HQ for existing practice accounts. `user.organizations` lists the organizations a practice account administers; every `/api/organizations/{id}` route checks the membership again through `services.organizations.organization_admin` (404 otherwise, HQ included). The person still signs in through a practice membership |
| No PHI without a membership | the organization pages show practice names, statuses, plans, user and active-provider counts, combined insights (`services.organization_insights`: per practice notes read, approved, on time, outcomes and the Medicare estimate difference) and the combined plan. Opening a practice needs an active membership there; `POST /api/organizations/{id}/practices/{pid}/access {role, reason}` (`services.organization_people.grant_own_access`) gives one, refused while a live membership exists, recorded as `access granted by organization admin` in that practice's access log and HQ activity and emailed to its admins without the reason |
| People and locations | `POST /api/organizations/{id}/people {name, email, practices: [{practice_id, role}]}` enrols one person in several practices with a role each and sends one email; `POST /api/organizations/{id}/practices {name, time_zone, agreed}` (`services.organization_practices.add_location`) creates a practice in the organization and in combined billing with the creator as admin |
| Domain claims | `services/domain_claims.py`, for a practice (`/api/practice/domains`, admins) or an organization (`/api/organizations/{id}/domains`, naming the practice people join): claim (public email services and their subdomains refused, `services.email_domains`), check the TXT record `bodha-verify=<token>` through `adapters.dns_txt.TxtResolver`, or email a link to `admin@`, `administrator@`, `hostmaster@`, `postmaster@` or `webmaster@` the domain (`POST /api/domain-verifications {token}` from `/verify-domain`, no session), then set the join mode and role (automatic joins never as admin) or release. One verified, unreleased claim per domain |
| Joining | `services.domain_join` and `services.signup_join`: email sign-up with a claimed domain emails a signed 72-hour `/sign-up/join#<token>` link instead of creating a practice (`POST /api/signup/join/offer`, then `POST /api/signup/join {token, join}`: request, join, or start the person's own practice); a sign-in service sign-up shows the offer in `PendingIdentity.join` and `POST /api/signup/identity/join {name}` joins and signs in or requests. An automatic join into a full practice becomes a request. Requests notify the admins' inbox (`join_requested`); `GET /api/team/join-requests`, `POST .../{id}/approve {role}` (the 0037 invite) and `.../decline` (admins). Every request and automatic join is a `domain_join_requests` row and an access-log entry |
| Retention | closing an organization (HQ, no live subscription) takes its practices out of it, releases its claims and ends its admins; `bodha_purge_organization` after `RETENTION_DAYS` removes its single sign-on connection with its versions and used assertions, its claims, their requests, its subscription, its memberships and the accounts of people in no practice and no other organization |

## Inbox

Decision: [0042](decisions/0042-inbox-upload-matching-queue-views-hq-page.md).

| Piece | How it works |
|---|---|
| Writing | `services.inbox.notify(db, practice_id, user_ids, Notice)` adds one row per person with an active membership in that practice, in the writer's transaction. A payload carries only the keys `PAYLOAD_KEYS` lists for its kind, strings of at most 64 characters, never a name, code or note text |
| Writers | a signed addendum (`provider_signing.sign_set`) tells the request's sender (`provider_answered`, question count; and by email unless they turned it off); a level disagreement tells the snapshot's approver (`level_disagreed`; the email stays); an expired request tells its sender (`request_expired`, purpose; and by email unless they turned it off); a mention tells each person named but the author (`mentioned`, comment id and whether it is on a finding; the email stays); a training set tells each trainee (`training_assigned`, run id and note count, no note id); a subscription becoming past due tells every active admin once (`payment_failed`, last day of access); a plan with no live subscription ending within `PLAN_ENDING_DAYS` (three) tells every active admin once per end date (`plan_ending`, hourly from the worker); a compliance return made before [0102](decisions/0102-engineering-leftovers-of-6-december.md) told the flagger, else the assignee, else the last person who decided on the note (`compliance_returned`, the reason key; old items still show); a clearinghouse rejection tells the practice's active admins and billers (`claim_rejected`, the source `999` or `277CA` and the claim count, with the note when it is one claim) |
| Reading | `GET /api/inbox?offset=` (note readers; 50 a page, unread first, newest first) answers the caller's items in the session's practice with the note's patient and date of service joined at read time, and writes `listed inbox`; `GET /api/inbox/count` the unread count; `POST /api/inbox/read` `{ids}` or `{all: true}` marks the caller's own items read and answers the new count. `/inbox` lists them and opens the note, training or plan |

## Upload matching

| Piece | How it works |
|---|---|
| Preview | `POST /api/uploads/preview` (every staff role, [0064](decisions/0064-everyone-uploads.md); multipart `files`, at most `UPLOAD_REQUEST_FILES` (100) files and `UPLOAD_REQUEST_MB` (100 MB) a request, as for `POST /api/uploads`: a 101st file is a 400 while the form is parsed and a larger body a 413 before it is read): each file passes `note_files.note_file` (a `.docx` is set into a PDF), page 1 is read with `adapters.pdf_text.read_first_page_text` (an unreadable or scanned page reads as empty) and `services.upload_matching.match_file` proposes provider, date of service, place and patient, each with a confidence; `overall` is the weakest of provider, date and place, `to_check` lists the fields (`provider`, `service_date`, `place`) below 0.8, and `place_read` is true only when the page labels the place (the provider's usual place the matcher falls back on is not taken as read, [0092](decisions/0092-upload-guesses.md)). `services.payer_matching.payer_in` adds `payer_id`, `payer_confidence` and `payer_confident` (at or above 0.8 the screen applies it, below it only suggests it); the payer never enters `overall` or `to_check`. Files whose SHA-256 a note of the practice holds come back `duplicate`. No model call; writes `previewed uploads` |
| Rules | provider: a valid NPI of an active provider 0.99, first and last name 0.9, a surname no other provider has 0.6. Date: labelled (date of service, DOS, service date, visit date, date of visit, encounter date) 0.95, 0.99 when the file name's date agrees and 0.6 when it does not, else the file name's 0.85, else the first page date not after a birth-date label and not in the future 0.5. Place: labelled by code or name 0.95, else the provider's usual place 0.8. Patient: labelled 0.9, else the file name's 0.85. Payer, among the practice's active payers: a listed name after an insurance label 0.9; a labelled Medicare beneficiary identifier or Medicaid member id with exactly one payer of that plan type 0.85; plan words after a label with exactly one payer of that plan type 0.7; a listed name elsewhere on the page 0.6. A member id is matched, never returned, stored or logged |
| Submit | `details` carries each file's `provider_id`, `service_date`, `place_code` and `payer` over the form's defaults of the same names; `uploads.grouped_files` makes one batch per provider, date and place in the order first seen, and every file is checked before anything is stored. A file's `payer` key, even `null`, is its choice; without it the form's `payer` applies, then the provider's usual payer. A chosen payer must be active (`{file}: choose an active payer`). The answer lists `batch_ids` (`batch_id` is the first); a planned batch whose files are all already uploaded opens no batch, so `batch_ids` can be empty and `batch_id` null. `upload_run` (a UUID the screen draws once per upload, else a 422) ties the requests of one upload together: a batch opened by upload carries it in `batches.upload_run`, and a file whose provider, date, place and visit type match a batch the same person opened by upload in the practice under the same run joins it instead of opening another. A file a note in one of those batches already holds is answered under `accepted`, not `duplicates`, and its batch is named even when every file of its plan was held, so a request tried again after its answer was lost answers as it first did; a file held anywhere else stays a duplicate. The run is looked up after the provider rows are locked, so a retry that arrives while the first try still runs waits for it ([0101](decisions/0101-large-uploads.md)) |

## Intake

A practice can drop PDF or Word (`.docx`) notes into its own prefix, email them, or have Bodha pull them
from its EHR, instead of uploading them. Word notes are set into a PDF as they arrive (`uploads.received_file`). Every path ends in the same checks and batches as an upload
(`services.uploads`):

```mermaid
flowchart LR
    dropped["Files dropped on any practice page"] --> screen["Upload notes"]
    chosen["Files chosen on Upload notes"] --> screen
    screen -->|"POST /api/uploads/preview"| preview["Page-one matching: provider, date, place, patient and payer, each with a confidence"]
    preview -->|"rows under 0.8 checked by the person, then POST /api/uploads"| store
    folder["Watched folder: inbox, provider folder, day folder"] -->|"worker, every minute"| renamed["Renamed to the SHA-256 name, provider from the folder, date from the day"]
    renamed --> store
    mail["Email to the practice's intake address"] -->|"SES and the intake function, worker every minute"| gate["Known address, spam and virus PASS, DMARC PASS, allowed sender"]
    gate --> pageone["Page-one matching: provider and date at 0.8 or more"]
    pageone --> store
    ehr["Practice EHR over FHIR"] -->|"worker, every 15 minutes per practice"| fhir["Current, final DocumentReference: date from the Encounter, provider by NPI"]
    fhir --> store
    store["Upload checks on every file, PDFs stored, one batch per provider, date and place, billed code set revision 1"] --> queued[("A queued analysis per note")]
```

Each path takes the payer page one names at 0.8 or more (or the one the person chose at upload), else
the provider's usual payer, else none ([0059](decisions/0059-payer-known-when-the-note-is-read.md)); an
EHR pull reads no FHIR Coverage yet and takes the provider's usual payer.

### Watched folder

| Piece | How it works |
|---|---|
| Settings | `practices.intake`: `enabled`, `prefix` (`inbox` or `inbox-…`, always under `practices/{practice}/`), `provider_by_folder` (folder → active provider), `place_code`, `visit_type`. `GET` and `PUT /api/practice/intake` (admins) answer exactly these, never the storage path; the admin section is `components/shared/intake/IntakeSettings.tsx`, which shows whether PDFs are being read. Writes `intake saved` |
| Layout | `practices/{practice}/inbox/{provider folder}/{YYYY-MM-DD}/{file}.pdf` or `.docx`; the day folder is the date of service. `processed` and `rejected` are reserved folder names |
| Poll | `services.intake.poll_intake(db, store, now) -> int` (notes created), with a `ListingStore` (`adapters/object_listing.S3ListingStore`). Each enabled, open practice is polled under a Postgres advisory lock held on its own connection (`pg_try_advisory_xact_lock`), so two workers never ingest the same practice at once. Files are grouped by folder and day; every file is first renamed in its folder to `intake.arrival_name`: the SHA-256 of its content, ` - {CPT}` when the name carried a CPT code, and its suffix, so a patient name in a file name lives at most one poll; a name already of that shape is kept. Then each is set into a PDF when it is a Word file (`uploads.received_file`) and checked with the upload checks (`note_files.check_pdf`, `uploads.billed_codes_for`, codes from the renamed file name), takes the payer its page 1 names at 0.8 or more (`payer_matching.payer_in`), else the provider's usual payer, else none, and each group goes through `uploads.create_intake_upload` as one batch: `batches.source` `intake` with no `created_by`, billed code sets with no actor, and the `uploaded notes` access entry by `Bodha intake` (`audit_log.record_system_access`, actor id `bodha-intake`, kind `user` because the access log allows only user and provider). Upload history shows Intake as the uploader |
| Results | accepted files move, as they arrived, to `inbox/processed/{day}/{sha256}.pdf` (or `.docx`); files in the wrong place, of the wrong type, for an unmapped folder, a future date, a failed check or a duplicate move to `inbox/rejected/{day}/` with a `.reason.txt`. Writes the `uploaded notes` access entry and an `intake processed` activity with counts |

### Email

A practice can email or forward PDF or Word (`.docx`) notes to its own address instead
([0046](decisions/0046-email-intake.md)).

| Piece | How it works |
|---|---|
| Address | `POST /api/practice/email-intake/address` (admins) issues `{16 base32 characters}@{EMAIL_INTAKE_DOMAIN}` and retires the current one; `DELETE` retires it (email intake off). `GET /api/practice/email-intake` answers `available` (whether Bodha has an intake domain), the address and since when, earlier addresses and the allowed senders. Writes `email intake address issued` and `email intake address retired` |
| Senders | `POST /api/practice/email-intake/senders {sender}` allows an address or a whole domain (a public mail service only by address; 409 for one already allowed; at most 100); `DELETE …/senders/{id}` removes one, keeping the row. Writes `email intake sender added` and `removed` |
| Receiving | SES receives for the domain (TLS required, spam and virus scan), stores the raw message at `ses-inbound/{message}` in the inbound mail bucket (SES cannot write into a bucket with an Object Lock default retention), then the function writes `ses-inbound/{message}.json` with the envelope recipients and the spam, virus, SPF, DKIM and DMARC verdicts |
| Worker | `services.email_intake.poll_email_intake(db, store, now, inbound=...)` every minute, under one advisory lock: for each envelope in the inbound store it copies the message to `ses-retained/` in the documents store, reads it (`services.intake_mail`), records one `intake_messages` row per address it names (recorded once per message and address), commits, and deletes the message and envelope from the inbound store |
| Refusals | in order: unknown address; then a message carrying a pending test reference of that address is recorded as `test`; then retired address, practice not open, spam or virus verdict not `PASS`, DMARC not `PASS`, sender not allowed (the single `From` address or its exact domain), no PDF or Word attachment (`no_pdf`), more than 50 attachments. A refused message is recorded and nothing in it is read |
| Files | each attachment is renamed to its checksum name (`intake.arrival_name`), set into a PDF when it is a Word `.docx` (`uploads.received_file`; anything but PDF and `.docx` is refused as "only PDF and Word (.docx) files are read"), checked (`uploads.file_problem`: PDF signature, `MAX_UPLOAD_MB`, codes from the name), and matched from page 1 (`upload_matching.match_file`); provider and date of service must each reach 0.8, the place is the matched one or the intake place of service, the visit type the intake one, and the payer the one page 1 names at 0.8 or more (`payer_matching.payer_in`), else the provider's usual payer, else none. Accepted files become one batch per provider, date and place (`uploads.stage_intake_upload`, uploaded by Bodha intake) in the same transaction as the message row; refused files are listed with their reason. A message with no accepted file is refused as `files_refused` |
| Test | `POST /api/practice/email-intake/tests` (five an hour per practice) emails the current address from `MAIL_FROM` with `Bodha intake test {id}.{token}` in the subject and stores the token's SHA-256; the message that carries it is recorded as `test` and sets `arrived_at`, read by `GET …/tests/{id}`. Writes `email intake test sent` |
| Received | `GET /api/practice/email-intake/messages?offset=` (admins, 50 a page): time, sender, outcome, reason, counts and each file's outcome, reason and note; never a subject, body or file name |
| Screen | Settings, Setup, Automatic intake: `components/shared/intake/EmailIntake.tsx` (address with Copy, New address and Turn off, allowed senders, Send a test, Received) above the watched folder |

### EHR over FHIR

Bodha pulls signed notes from the practice's own EHR as a SMART on FHIR Backend Services client
([0060](decisions/0060-ehr-connection-over-fhir.md)).

| Piece | How it works |
|---|---|
| Key | `POST /api/practice/ehr-connection/key {algorithm}` (admins; `RS384` RSA 3072 by default or `ES384`) makes a key pair (`adapters.smart_backend.new_key_pair`), seals the private key (`services.ehr_keys`, `core.secret_box.SecretBox` under `EHR_KEY_ENCRYPTION_KEY`) and retires the current key. `GET /api/ehr/jwks/{key_set}` (no sign-in) publishes the current public key; the address is shown as `{APP_URL}/api/ehr/jwks/{key_set}` with the key id, grant type `client_credentials` and authentication `private_key_jwt`. Writes `connection key created for the EHR` or `replaced` to the access log |
| Settings | `PUT /api/practice/ehr-connection {base_url, client_id, scopes, note_types, start_date}` (admins) checks them (`services.ehr_settings.clean_settings`: https base without a query, system scopes that read DocumentReference, Encounter and Practitioner, at least one note type, a start date within 730 days and not in the future), reads `{base}/.well-known/smart-configuration` for the token endpoint (refusing an EHR without `private_key_jwt` or `client_credentials` when it lists them) and adds a revision. `POST …/pause` and `…/resume` add revisions. `GET /api/practice/ehr-connection` answers `available`, `status` (`unavailable`, `off`, `incomplete` without a key, `paused`, `pulling`), the registration, the settings, the default scopes and the last run. Each writes the access log |
| Test | `POST /api/practice/ehr-connection/tests` (ten an hour per practice; `services.ehr_checks.check_connection`) reads the SMART configuration again, gets a token with a signed assertion, and reads the CapabilityStatement (FHIR 4.x), stopping at the first failure; each step answers a lowercase detail without the EHR's own error text. Writes `connection to the EHR tested` |
| Pull | `services.ehr_pull.poll_ehr_connections(db, store, outbound, now)` every minute from the worker: each open practice with a current unpaused revision and a key whose last run started 15 minutes ago or more, under a per-practice advisory lock (`core.db.exclusive_job`). A run is inserted with the cursor of the last finished run of the same base URL, note types and start date, then reads `DocumentReference?status=current&type=…&date=ge{start}&_lastUpdated=ge{from}&_lastUpdated=lt{to}&_count=50` in windows of at most seven days ending two minutes before now, following `next` links, and finishes once with the outcome, counts and the end of the last complete window. It stops after 200 pages, 200 documents or ten minutes as `partial`; a failure (`token_refused`, `rate_limited`, `foreign_link`, `server_error` and the rest) keeps the last cursor |
| Documents | `services.ehr_documents.take_document`: documents already recorded for that base URL are skipped; another type, status or a date before the start is counted as skipped; otherwise the document must be `docStatus` `final`, its date of service is the Encounter's start in the practice time zone (else the context period), its provider the first referenced Practitioner whose NPI is an active provider's, its place a CMS place-of-service coding on the Encounter, the Encounter class, the provider's place, 11 for ambulatory, or the intake place. The PDF, Word (`.docx`), HTML or text attachment, preferred in that order (inline or fetched, size and SHA-1 checked; Word set into a reproducible PDF by `adapters.word_note` with the original kept, HTML and text by `adapters.note_pdf`) gets the checksum name and the upload checks; a held checksum is a `duplicate`; else `uploads.stage_intake_upload(..., source="fhir", opened=...)` adds it in a savepoint to the run's batch for that provider, date and place (`Bodha EHR connection` in the access log, EHR as the uploader), with the provider's usual payer as the note's payer (no FHIR Coverage is read yet; [0059](decisions/0059-payer-known-when-the-note-is-read.md)). One `ehr_documents` row per document, committed with its note |
| Outbound | `adapters.guarded_http.OutboundHttp`: https only, every resolved address public, TLS verified, no environment proxies, 5 s connect and 20 s read, a byte limit on each answer, three attempts with backoff on timeouts, connection errors, 429 and 502 to 504, `Retry-After` up to 30 s, 0.2 s between requests, redirects only within the same origin. `adapters.fhir_client.FhirClient` keeps the token for the run (renewed before it lapses and once on a 401) and refuses any link outside the base URL |
| Records | `GET …/runs?offset=` (20 a page) and `GET …/documents?offset=` (50 a page), admins: outcome, reason, counts, the FHIR document id and the note |
| Screen | Settings, Setup, EHR connection: `features/setup/ehr/EhrConnectionPanel.tsx` (status, registration with Copy, settings, Test connection, Pause and Resume, Recent pulls and Documents) |

How a practice drops files or connects its EHR: [DEPLOY-INTAKE.md](DEPLOY-INTAKE.md); the email intake function: [infra/ses_intake](../infra/ses_intake/README.md).

## Query governance

Provider queries follow the AHIMA/ACDIS compliant query practice (2026 draft, Section XI).

| Piece | How it works |
|---|---|
| Repeat queries | `query_governance.repeat_query_blocked(db, note, keys)` returns the keys already asked on the note (requests sent or answered; an expired request no longer blocks, [0082](decisions/0082-provider-requests-that-respect-the-provider.md)) with no note text revision since, other than the addendum that request produced; `refuse_repeat_queries` raises 409 for them |
| Metrics | `GET /api/insights/queries?days=` (insight readers; 7, 14, 30 or 90). Per provider and in total: queries (questions in requests that were not cancelled), queries per 100 notes uploaded in the period, answered share, median hours from sending to signing, agreed share (an answer other than No, Clinically undetermined or Other, written questions aside) and repeated share (a key already asked on the same note) |
| Escalation | Notes waiting on a request still `sent` with a live link whose first email went 48 hours ago or more are counted in the admins' morning email (`services.attention`, `worklists.asked_and_open`); once that email reaches an admin, `attention.mark_escalated` sets `escalated_at` and records `provider requests escalated` with the count. No separate escalation email ([0084](decisions/0084-morning-email-names-what-needs-help.md)) |
| Addendum export | `GET /api/notes/{id}/addendum.txt?request_id=` (note readers): the signed addendum (the latest, or the request named) headed `ADDENDUM — dated {signed} — signed by {provider, credential} — refers to the visit of {DOS}`, dates in the practice time zone, for pasting into the EHR. Writes `exported addendum` |

Decision: [0017](decisions/0017-remittance-intake-query-governance.md).

## Quality programme

Bodha's accuracy is measured by people who cannot see what Bodha suggested, and autonomy is earned from
those measurements.

The evaluation harness, from the synthetic gold set to the report (runbook in
[OPERATIONS.md](OPERATIONS.md#load-the-synthetic-gold-set-and-report-its-accuracy)):

```mermaid
flowchart LR
    cases["tools/gold_set/cases.json: 60 synthetic notes with expected claims"] --> checks["gold_checks.py: code sets, NCCI, Medicare rules, levels rebuilt from MDM and time"]
    cases --> render["render_notes.py: one PDF per case"]
    checks --> loader["load_gold_set.py over the public API"]
    render --> loader
    loader -->|"upload with its payer, wait for the read, record the expected claim, approve"| practice["Evaluation practice"]
    practice -->|"POST /api/quality/eval-cases"| evalcases[("eval_cases: the expected claim")]
    evalrun["Run evaluation: POST /api/quality/evaluations"] --> worker["Worker: run_next_evaluation reads each case twice, from the claim as uploaded and the payer at approval"]
    evalcases --> worker
    worker --> results[("eval_runs: agreement per element and between the reads, raw replies in S3")]
    results --> report["report_gold_set.py: methods, results by element and group, every disagreement"]
    results --> screen["Insights, Quality, Evaluation: latest run, trend, dropped"]
```

| Piece | How it works |
|---|---|
| Blind audit | `POST /api/quality/samples` (admin, compliance): `services.audit_samples.draw_sample` draws N approved or exported notes for the practice, a provider or a specialty with a date of service in the period (default 40, 150 for a specialty), shuffled with a seed recorded in the activity entry, and assigns them round-robin to the chosen reviewers, never to the person who approved the note. The draw is one `audit_runs` row (purpose, scope, provider, specialty, period, requested, `created_by`, status) and each note one `audit_samples` row with its `run_id` (`purpose` `audit`) and `result.position`. At drawing time `result.reference` freezes Bodha's suggested claim and the final claim. Bodha's claim is rebuilt from the billed claim as uploaded (`code_sets.original_codes`) and the current analysis's report (`findings.suggested_claim`, every suggestion at its default choice; the analysis id is `analysis_id`), so a coder's billed-code edit never reaches it ([0053](decisions/0053-blind-audits-read-the-claim-as-uploaded.md)). The run id is the sample id of every route. Writes `started blind audit` with the note count and seed |
| Blind form | `/insights/quality/review/{sample}` and `/training/{sample}` (note readers, reached from Assigned to you on Today and Training). `GET /api/blind-review/{sample}/next` returns only the next open item of the caller: its id, position and the current note texts; `GET /api/blind-review/items/{item}/document` signs the PDF link. Nothing else about the note leaves the server. `POST /api/blind-review/items/{item}/answer` checks the E/M code, every ICD-10-CM code (billable in the release for the date of service) and the modifiers, stores the answer, compares it with both frozen references (`services.agreement.compare_elements`) and marks the run `done` when no item is left open (under a row lock on the run). While the caller has an open item for a note, `api/blinding.SightedReader` and `SightedDecider` (`blind_review.refuse_blind_note`) answer 403 "This note is in your blind audit" on `GET /api/notes/{id}`, its `/document`, `/document/file`, `/document/words`, `/defense-packet`, `/claim-checks`, `/day` and `/addendum.txt`, and on `PUT /api/notes/{id}/decisions` and `/billed-codes`; other users are unaffected. Writes `opened note for blind review` and `coded note blind` |
| Agreement | `services.agreement`: per note, E/M exact match and its direction (`higher`, `lower`, `family`, `absent`), ICD-10 matched, compared and reference counts with missing and extra codes, exact modifier set match. `summarize` gives Wilson 95% rates (`core.statistics.wilson`) for the per-note measures (E/M exact, Bodha higher, Bodha lower, ICD-10 exact set, modifiers) and per-note bootstrap 95% intervals (`core.statistics.bootstrap_ratio`: 2,000 resamples of the notes, fixed seed, 2.5th and 97.5th percentiles) for ICD-10 precision and recall, with their F1. `visit_agreement` is the E/M exact rate alone |
| Results | `GET /api/quality/samples` lists the runs of the practice with progress, status, reviewers, `started_by` and the E/M exact rates; `GET /api/quality/samples/{sample}` (admin, compliance): the summary against Bodha and against the final claim, the same per provider, and one row per note; the references of a note stay hidden until it is coded. Writes `opened audit results`. Screen: `/insights/quality` (Insights, Quality, Blind audits), chart and table views; admins assign training sets under its Training view |
| Evaluation set | `POST /api/quality/eval-cases` (admins) marks an approved note: `eval_cases.expected` holds the final claim, its E/M code, MDM level, ICD-10 codes and modifiers, the place of service and the analysis it came from |
| Evaluation run | `POST /api/quality/evaluations` (admins) queues an `eval_runs` row with `GEMINI_MODEL` and `PROMPT_VERSION`. The worker calls `services.evaluation_runs.run_next_evaluation` (or `run_evaluation(db, run_id, deps)`), which claims the row `queued` → `running` with `FOR UPDATE SKIP LOCKED`, rebuilds each case's review inputs from its analysis context, the billed claim as uploaded (code set revision 1 through `code_sets.original_codes`, so a coder's billed-code edit never becomes the input), the payer the note had at `approved_at` (from `note_changes`, `note_change_history.value_at`; a later change does not count, [0059](decisions/0059-payer-known-when-the-note-is-read.md)) and current note texts without writing to the note, runs `deps.review` twice, derives Bodha's claim from each report with `findings.suggested_claim`, stores the raw replies under `practices/{practice}/evaluations/{run}/{case}-{attempt}.json`, and records per case the agreement of the first read with the expected claim and of the two reads with each other, and `lines`: procedure lines, add-on codes (G2211 and the prolonged time codes), units and place of service (`services.line_agreement`). The summary has a Wilson rate per element and `case_counts`, the notes behind each; procedure lines and add-ons count notes where either claim has one, units notes sharing a line. Runs stored before that lack the keys and still read ([0055](decisions/0055-evaluations-score-claim-lines.md)). A case the model cannot read keeps its error; a run with no scored case is `failed` |
| Gold set | `tools/gold_set/`: 63 synthetic notes with expected claims by construction (`cases.json`, validated against the code sets by `gold_checks.py`), `render_notes.py` (PDFs into the ignored `tools/gold_set/out/`), `load_gold_set.py` (loads them into an evaluation practice through the public API, idempotent by the case id in the file name) and `report_gold_set.py` (methods and results of the latest run, with the claim line elements and their disagreements). Runbook in OPERATIONS.md; decision [0049](decisions/0049-synthetic-gold-set.md) |
| Drift | `GET /api/quality/evaluations` lists runs with the model and prompt version and compares each finished run with the previous one: E/M exact, ICD-10 F1 or modifier agreement more than five points lower is `dropped` (the claim line elements are not tracked). Screen: Insights, Quality, Evaluation shows the latest finished run, its claim line elements with their intervals and case counts (a dash for runs without them), the run trend and table, the evaluation set and the level mix. `GET /api/quality/level-mix` compares the MDM level of Bodha's suggested E/M code on notes seen in the last 30 days with the 90 days before (chi-square test of homogeneity, sparse levels pooled, `shifted` below p 0.05, `not_enough` under 30 notes a window) |
| Earned autonomy | `services.autonomy.provider_eligibility`: the provider's notes in the latest `done` audit run that contains them (by its last coding time) must number at least 30, with the Wilson 95% lower bound of E/M exact agreement at least 90% and Bodha higher on at most 5%. `PUT /api/quality/providers/{id}/auto-approve` (admins) turns `providers.auto_approve` on only then. `services.auto_approval.auto_approve_eligible(db, note)` also needs the note ready in the approve lane with reason `matches`, never flagged or through compliance, no review items, critical audit risks or copied-text, repeat-visit and outside-AI risks ([0091](decisions/0091-repeat-visit-windows.md), [0100](decisions/0100-notes-from-outside-ai-tools.md)), no open questions or sent request, the provider still eligible, and the note not one of the one in ten held for a person (`held_for_quality_check`: first eight hex digits of SHA-256 of the note id, modulo 10). `auto_approve(db, note)` writes the final code set with reason `auto` and no actor, and an `approved` access entry by `Bodha (auto)`; the caller commits |
| Training | `POST /api/training/sets` (admins) draws a set with `purpose` `training` for one trainee (an `audit_runs` row like an audit). `GET /api/training` lists every run with items assigned to the caller with running scores against the final claim; after each answer `GET /api/blind-review/items/{item}/feedback` shows the trainee's codes, the final claim, Bodha's suggestion and the suggestions with their evidence. Writes `opened training feedback` |

Decision: [0020](decisions/0020-measured-accuracy-and-earned-autonomy.md).

## Quality measures and usage timing

| Piece | How it works |
|---|---|
| Practice measures | Settings → Setup → Quality measures, in a custom list: "Add your own" (`POST /api/mips/practice-measures`), Edit (`PUT /api/mips/practice-measures/{key}` with `expected_version`) and Retire (`POST /api/mips/practice-measures/{key}/retire`; refused while the measure is on the saved list), practice admins only. `codes/practice_measures.py` checks the name (never a CMS title), the identifier (never a CMS number or a key), the text and the codes; `GET /api/mips` lists the live measures under `practice` and `PUT /api/mips` takes their keys beside CMS ids |
| Practice rules | `services.practice_rules.practice_rules` reads Setup's Coding rules (common codes, modifier rules, coding preferences) and Documentation rules (signature, time, medical necessity), each squeezed to one line of at most 2000 characters, into `ReviewInputs.practice_rules`; the analysis context records them with the listed codes. The prompt quotes them as data in a PRACTICE RULES block that never relaxes a rule. The billed-code review returns `opportunities`: `ai/opportunities.listed_opportunities` keeps only codes the practice listed (`codes.billing_codes.procedure_codes_named`), not billed, not E/M, on the CMS fee schedule list and with a quote; `code_additions.opportunity_findings` makes each a `code_review` add finding `listed:<code>` unless another finding already proposes the code, so the coder accepts or keeps it like an add-on. Every task is told to ignore reviewer commentary pasted into a note ([0075](decisions/0075-practice-rules-reach-the-engine.md)) |
| Review | `services.mips_lists.practice_mips_scope` puts the latest live version of each listed key in `MipsScope.practice_measures`; the analysis context records `mips_measures` and the version ids in `practice_measures`, which evaluation runs reuse. The prompt names each by `PRACTICE #P001` and quotes its definition as data in a JSON block (`ai/prompts/mips_practice.py`); `ai/practice_mips.py` keeps answers for listed keys only, with the stored name and the practice's codes |
| Usage timing | `POST /api/usage/events` (any practice role; billing-only sessions 403 `plan_ended`, HQ 403) takes at most 50 events, checks each step against its task, the 60-second stall floor and the decision fields, and stores them with the session's role. `GET /api/insights/usage?days=` (practice admins; Insights → Usage) and `GET /api/hq/usage?days=` (HQ Usage) give per task and role, and per task, step and role, counts, people and the 25th, 50th and 75th percentiles; no per-person figures |

Decision: [0045](decisions/0045-practice-measures-and-usage-timing.md).

## Browser journeys and the production canary

| Piece | How it works |
|---|---|
| Stack | the `e2e` CI job runs Postgres, moto (S3), the API and the worker with `GEMINI_BACKEND=demo` and `APP_ENVIRONMENT=staging`, messages written to `MAIL_OUTBOX_DIR`, and `next build` then `next start` with `SITE_URL=http://localhost:3000` and `ADMIN_URL=http://admin.localhost:3000` |
| Seed | `python -m tests.e2e_seed <scenario> --tour-version N` (`backend/tests/e2e_seed`) prints one JSON line: the synthetic people (password, two-step secret), practices, providers, notes and file paths a journey needs. It calls the API on `E2E_API_URL` with the `Host` of the practice or the HQ site and access tokens from `services.auth.access_token_for`; invitations are accepted from the outbox; the seeding HQ account and two-step secrets are written to the database. Notes are `tests.fakes.text_pdf` pages whose demo outcome is chosen by their text, read by the running worker. It refuses production and any model backend but the demo |
| Journeys | `frontend/e2e/journeys` (the `chromium` project), one Playwright file per day of work: self sign-up, the admin's first day, upload and the queue, a coder's review by keyboard, a sampled review round (drawn from the queue's round panel, samples marked right, the rest approved together; its practice sits in a time zone away from the 07:00 daily draw and has the audit check off), asking the provider, a compliance return, the claim lines export, switching practices and the organization area, appearance, the HQ console, the public verify page and the canary rehearsal. Each test seeds its own synthetic practice; `support/` signs in (TOTP computed from the seeded secret), reads the outbox, drops files on the page and runs axe (serious or critical violations fail). A failed test keeps a trace and a screenshot |
| Sweep | `frontend/e2e/sweep`: `world.setup.ts` seeds `sweep-day` once; every visit reads that world with a session each worker opens per person (`python -m tests.e2e_seed.sessions`, `services.auth.start_session`). Each screen, role, dialog, phone width and reduced motion is checked with axe, Tab reach and focus indicator of the primary action, and dialog focus trap and return. Three projects run the same files: `sweep` (light, default text), `sweep-dark` (the browser's dark scheme, so System turns dark) and `sweep-larger` (Larger text kept on the device, the person's saved appearance answered with the same); a few screens also run with Reduce motion on and off ([0065](decisions/0065-appearance.md)) |
| Canary | `frontend/e2e/canary` with its own config, run nightly by `.github/workflows/canary.yml` in `CHARTMATE-APP` against production: readiness on both hosts, then the pages whose reads write nothing, with every API request other than reads and sign-in aborted and reported. The walk (`canary/walks.ts`) is rehearsed in every CI run by `journeys/canary-rehearsal.spec.ts` with seeded canary accounts |

Decisions: [0050](decisions/0050-browser-journeys-and-production-canary.md), [0062](decisions/0062-accessibility-sweep-of-every-screen.md).
