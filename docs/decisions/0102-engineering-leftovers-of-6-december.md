# 0102 Engineering leftovers of 6 December: simultaneous invites, one level answer, Return to coder and the original Word file

Date: 2026-12-06

Context: a sweep of open engineering items in production: invites that can collide, a provider answer
protected only by a row lock, a downgrade that could drop review rounds, private copies of the visit
finding's kind and two loose interfaces, the API's leftover Return to coder (0066), the Word original
reachable only through the audit package (0068), the PDF viewer's unverified policy and files (0090) and
retired Stripe settings still in OpenTofu (0074).

## Choice

- **Invites sent at the same moment.** Every invite path (team, provider sign-in, HQ appointing a practice
  admin, HQ naming an organization admin, an organization adding a person, the HQ team) starts with
  `account_lookup.hold_email`: a transaction advisory lock on the normalised email, taken before the
  account is looked up (a provider invite holds the provider row first and a join approval the request row
  first; no path takes those locks in the other order). The second of two invites waits for the first to commit and then answers
  exactly as it would a moment later: 409 when the person is already there ("this person is already on the
  team", "this email already signs in to this practice", "someone already uses that email"), or the person
  added when another practice or organization invites them; HQ appointing an invited admin twice gives
  `promoted`, as it always did. Rejected: catching the unique violation, which would answer 409 where the
  sequential answer is success and leaves the membership's own unique pair racing. The unique email
  constraint is unchanged.
- **One answer per visit-level request.** Migration 0038 adds `uq_provider_attestations_level_request`,
  unique on `request_id` where `purpose = 'level_change'`. Question requests are left out: their signed
  statements are guarded by the request row and its write-once answer, and before row locks a double
  submission may have left two `signed` rows that are true records. The upgrade locks the table, counts
  visit-level requests that already hold two answers and stops with the count and the query that lists
  them (OPERATIONS, Migration 0038); it removes no record. `record_attestation` writes inside a savepoint
  and answers that index's violation with 409 "this request was already answered" (`ALREADY_ANSWERED`,
  now one constant for both flows); `core.db.violated_constraint` names the broken constraint, so any
  other violation still fails loudly.
- **0035 refuses its downgrade** while `review_rounds` or `review_round_notes` hold rows, before it
  changes anything, as 0037 does.
- **House rules.** `services.finding.VISIT_KIND` (`"em"`, the visit finding's kind and key, the home a
  parallel change chose for the same constant) replaces the private copies (`VISIT_KIND` in four services,
  `VISIT_KEY`, `VISIT_LEVEL_KIND`) and the `"em"` literals that meant the visit finding in the services;
  the models' `SUGGESTION_KINDS`, which cannot import a service, keeps the literal, and the AI section,
  check and metric names that are also `"em"` are other things and stay. `review_rounds.check_sample` takes `result` (`agreed` or `changed`,
  the value `review_round_notes.result` stores), so `POST /api/rounds/{id}/samples/{note}` takes
  `{"result": ...}` instead of `{"agreed": bool}` (422 for the old body) and the web client passes the same
  value. `practice_setup.save_review_settings` takes a `ReviewSettingValues` dataclass.
- **Return to coder is gone from the API** (the follow-up 0066 left open). `POST
  /api/notes/{id}/compliance` takes `confirm` or `keep` (`approval.COMPLIANCE_DECISIONS`); `return`,
  `return_reason`, `ReturnReasonBody`, `note_returns.return_to_coder` and its helpers are removed, with
  the web client's `ReturnReasonChoice` and `RETURN_REASONS`. The call in `approval.py` was the compliance
  action itself; what reads earlier returns stays: `note_returns` (`open_return`, `undecided_items`,
  `return_records`), the decide-again rule and the bulk refusal for a returned note, the `returned` lane
  reason and headline, `history.returns`, `note.returned`, the `compliance_returned` inbox kind and its
  sentence, `RETURN_REASON_LABELS` and the `returned to coder` access-log action. Tests seed a return as
  the old action wrote it.
- **Original Word file.** `GET /api/notes/{id}/document/original` (note readers, refused in a blind audit
  like the PDF) serves the original kept next to the current `notes.file_key` as an attachment named
  `bodha-note-<first eight of the id>-original.docx`, `Cache-Control: no-store, private`, and writes
  `opened original Word file` to the access log; 404 "this note did not arrive as a Word file" otherwise.
  The note header carries `word_original`, read from the object store (`exists` on the derived key)
  rather than from the file name, because an EHR pull names every file `<sha256>.pdf` and Word is
  detected by content; a document replaced by a PDF or another Word file is followed. A store that does not
  answer (the S3 adapter's `exists` now raises `Unavailable`) reads as no Word file, so a note still opens and a
  save that committed is never reported as failed. Note review shows
  **Original Word file** beside the defense packet only then. The defense packet, the audit package and
  the original share `components/ui/DownloadButton`; `AuditPackageButton` is removed.
- **The PDF viewer in production**, checked read-only on 6 December: www.bodhaai.co sends `worker-src
  'self'` and no WebAssembly or eval source, and `/pdfjs/6.5.438/` serves the worker, both JavaScript
  decoders, the CMaps and the standard fonts with the one-year immutable cache and the page's policy.
  With `useWasm: false` pdf.js imports `jbig2_nowasm_fallback.js` and `openjpeg_nowasm_fallback.js`
  (allowed by `'strict-dynamic'`, since an import is not parser-inserted) and never compiles WebAssembly,
  so no `'wasm-unsafe-eval'` is needed. Nothing was wrong; what could break silently is now pinned: the
  copy list lives in `scripts/pdf-assets.json`, and `pdfAssets.test.ts` checks it against the adapter's
  paths and the decoders the shipped worker names, that every source exists in the pinned release, that
  `prebuild` and `predev` copy and that the image builds with `npm run build`; it also opens a PDF through
  the adapter with a stand-in pdf.js and checks `useWasm: false` and every URL on this origin next to the
  production policy. The web image's build step fails when `public/pdfjs/<version>/pdf.worker.min.mjs`
  is missing.
- **Retired Stripe settings.** The app reads no `STRIPE_PRICE_*` or `PAYPAL_PLAN_*` (0074, 0076).
  `infra/tofu` drops `billing.stripe_prices`, `billing.paypal_plans`, their key validation and the
  environment entries they made. The Stripe key and webhook secret were handed to the tasks only while
  `stripe_prices` was not empty; `billing.stripe`, a required bool, now decides that, so a
  `production.auto.tfvars` still written the old way stops at plan instead of silently dropping the
  Stripe secrets.

## Follows

- Amends [0043](0043-one-findings-list-and-returns.md) and
  [0066](0066-ask-for-addendum-and-questions-first.md) (the return decision is removed),
  [0068](0068-word-notes.md) (the original is offered on note review),
  [0074](0074-per-chart-billing.md) (its infra leftover is done; the price archive in Stripe stays with
  the owner), [0088](0088-colour-groups-sampling-and-provider-level-steps.md) (the sample check body) and
  [0090](0090-original-pdf-in-note-review.md) (the files and policy are pinned).
- To apply: in `infra/tofu/envs/production/production.auto.tfvars` set `stripe = true` in `billing` and
  delete `stripe_prices`. The plan then replaces only the `api`, `worker`, `migrate` and `bootstrap` task
  definitions, whose container definitions lose the four `STRIPE_PRICE_*` entries with the Stripe and
  PayPal secrets unchanged. The services ignore task definition changes, so running tasks keep their
  revision until the next release, which copies the newest one. A plan that drops `STRIPE_SECRET_KEY` or
  `STRIPE_WEBHOOK_SECRET` means `stripe = true` is missing.
- Self sign-up, a first single sign-on sign-in and HQ creating a practice still create accounts without
  the email lock; one of them colliding with an invite to the same new email at the same moment can
  still answer 500. Taking the lock there needs each path's lock order checked first (single sign-on
  locks the practice before it creates the account).
- Every note detail response now asks the object store whether a Word original exists: one `HEAD` on S3
  per detail, decision and billed-code save.

## Amended 2026-12-06: the email lock on every path that creates an account

The three paths the Follows above left open now take `account_lookup.hold_email`, and so do the two that
sign-up hands on to (joining a practice by its email domain, by email or through a sign-in service):

- **Self sign-up by email** (`signup.request_email_signup`, the background task) takes it before it asks
  whether the email has an account. Of a sign-up and an invite sent at the same moment, a sign-up that comes
  second emails "You already have a Bodha Assure account", as it would a moment later; an invite that comes
  second adds the new practice's admin to the team (200).
- **Self sign-up with Google, Microsoft or Yahoo** (`signup.complete_identity_signup`) takes it after the
  rate-limit count, which commits, and before the account lookup. Second, it takes the existing-account path:
  the invited account becomes admin of the new practice, its invitation accepted. The same pending sign-up
  submitted twice would take that path too and make a second trial practice with a second sealed agreement,
  so a pending sign-up is used once: on the existing-account path, `signup._refuse_used` answers 409 "this
  sign-up is already complete; sign in" when the account already has a practice it signed up for through the
  same service at or after the pending sign-up was issued (the sign-up cookie's `iat`, whole seconds, against
  `practices.created_at` and the sign-up record's `accepted_by` and `method`). An invite makes no signed-up
  practice, and a later sign-up gets a later cookie, so neither is refused. Rejected: recording each used
  cookie, which needs a table (and a migration after 0043's lock) or a digest in the sealed sign-up record.
- **Joining by email domain** (`signup_join.complete_email_join` and `complete_identity_join`) takes it after
  the rate-limit count. Second, the email join answers 409 "this email already has an account; sign in
  instead", and the invite 409 "this person is already on the team".
- **A first single sign-on sign-in** (`sso_sign_in._sign_in`) takes it after the assertion is consumed
  (which commits) and before the account lookup, so before the practice row that `_new_person` locks for the
  seat count. Second, it signs in to the invited account and accepts its invitation; the invite answers 409
  "this person is already on the team".
- **HQ adding a practice with its admin** (`hq._practice_with_admin`) takes it before the account lookup.
  Second, the existing account becomes the new practice's admin, as when HQ names an email that already signs
  in, unless that account already has a practice of the same name (ignoring case) created in the last five
  minutes: then `hq._refuse_repeat` answers 409 "<name> was just added for this admin; refresh the
  practices", so a form submitted twice adds one practice. A second practice of the same name for the same
  admin is only refused for those five minutes.

**The lock order** of every path that creates or invites an account:

1. the row the request acts on, when there is one: the provider row (a provider sign-in invite) or the join
   request row (approving a request to join);
2. the email lock, after the request's last commit (a rate-limit count, a consumed single sign-on assertion)
   and before the account is looked up;
3. then practice or organization rows: the practice (HQ appointing a practice admin; a first single sign-on
   sign-in, for the seat count), each practice placed in practice id order, whatever order the request lists
   them in (an organization adding a person), the organization (HQ naming an organization admin).

The team invite, self sign-up, joining by email domain and HQ adding a practice lock no practice or
organization row (the practice sign-up or HQ adds is new). No path takes a practice or organization row
before the email lock, and none takes a provider or join request row after it.

Single sign-on now takes the email lock before the practice row, rather than every path taking the practice
row first. Inserting a membership takes a key-share lock on its practice row through the foreign key, which a
`FOR UPDATE` on that row blocks: a team invite holding the email lock while it inserts the membership, and a
single sign-on sign-in holding the practice row while it waits for the email, would deadlock, and Postgres
would end one of them with an error (a 500). Taking the practice row first everywhere would have meant locking
the practice in every team, provider and organization invite as well.

**Several practices** are locked in practice id order, after their organization when it is locked too.
Two admins adding people with the same practices listed in opposite order would otherwise each hold one
practice and wait for the other: `organization_people._placed_practices` checks the roles, then locks the
placed practices sorted by id and hands them back in the order listed. Closing an organization
(`organization_retention.close_organization`) and combined billing (`organization_billing.combined_practices`
with `lock=True`) lock the organization's practices ordered by id as well; unlocked, `combined_practices`
keeps its name order.

Tests: `tests/api/test_simultaneous_invites.py` sends each of the five at the same moment as a team invite for
the same new email and expects one account and the answers above, never a 500. It also sends one identity
sign-up twice at once and one HQ practice twice at once (one practice and a 409 each), and adds two people at
once to the same practices listed in opposite order (both added). `tests/api/test_identity_signup.py` sends
one pending sign-up twice in turn, `tests/api/test_hq_administration.py` adds a practice again by another
case of its name, under another name, and after the five minutes, and `tests/api/test_organizations.py`
checks that placed practices listed in descending id order are locked in ascending order with their roles.
