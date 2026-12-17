# 0150 Leaving combined billing bills the organization's period, and four engine guards

Date: 2026-12-17

## Context

A second review of the engine on 17 December asked for five rules. Every example below is synthetic.

1. [0044](0044-organizations-and-domain-join.md) says a practice that leaves combined billing keeps the copied
   plan and renewal, "so the practice keeps the period the organization paid for and then pays on its own". Per
   chart billing ([0074](0074-per-chart-billing.md)) records a chart only while the practice, or the organization
   it is combined with, has a live subscription, so it has to say who pays for the charts such a practice reads
   in that period, and for the charts recorded while it was combined and sent after it left.
2. Every way in should refuse a date of service after the practice's today, as email intake already did.
3. A claim needs the provider's last name, first name and suffix as their own parts for NM103, NM104 and NM107,
   which a display name with a credential, a suffix or more than two words cannot give.
4. Asking a provider, and asking again after a request expired, should happen only for a note ready for review.
5. Counting the practice's room for a person or a provider and adding them should happen under one lock.

## Decision

### 1. The organization pays for the period a leaving practice keeps (amends 0044 and 0074)

- A practice that leaves combined billing while the organization pays through a live subscription, and has no
  live subscription of its own, keeps the copied plan and renewal as before, and `practices.organization_pays_until`
  (migration 0069) holds that renewal day. Joining again clears it.
- `plan_limits.paying_subscription(db, practice, on=day)` is the practice's governing subscription; when that is
  not live and the day is not after `organization_pays_until`, it is the organization's subscription. The day is
  the practice's own date of the read: when a read is recorded and when a recorded read is sent.
- HQ taking a practice out of its organization (`detach_practice`) ends the copied terms that day and clears the
  marker (`organization_billing.end_organization_terms`), since the organization no longer holds the practice.
- Not chosen: ending the copied terms on leaving (reads already in flight and sends already pending would still go
  unbilled, and 0044 promises the period); refusing to leave while work is in flight (blocks a busy practice);
  billing the organization for any practice that once belonged to it (would bill trials, HQ-arranged plans and
  practices whose own subscription lapsed).

### 2. A date of service after the practice's today is refused

- `upload_dates.service_date_problem(service_date, today)` refuses a date after the practice's today (`the date of
  service YYYY-MM-DD is in the future`), then applies the existing gap rule. File names (uploads and audit
  uploads) and every plan, through every channel, use it with `today_in` of the practice's time zone. Today is
  taken.
- Both upload date pickers stop at the practice's today. `due_at` moved with it into `upload_dates.py`.

### 3. Provider names are kept in parts (amends 0051)

- `providers.last_name`, `first_name` and `name_suffix` (at most 60, 35 and 10 characters: NM103, NM104 and
  NM107) are set in the provider dialog under More, which opens by itself for a provider without a last or first
  name, and by the CSV import's columns of the same names. In the API a
  part left out or null keeps what is stored and an empty one clears it, so a client written before these fields
  cannot wipe them.
- A claim takes the provider's person from these fields only (`claim_inputs.provider_person`); readiness reports
  `provider.name` until the last and first name are set. NM107 carries the suffix and the 837 check holds it to 10.
- Migration 0069 drops a leading title (Dr, Mr, Mrs, Ms, Mx) and trailing credentials (MD, DO, NP, PA-C, FNP-C,
  PhD and the like, after spaces or commas, with or without periods, written in capitals or their usual form),
  takes a trailing Jr, Sr, II, III or IV as the suffix, and drops one middle initial between two words. It fills
  the parts only where two plain words are left: capitalised letters with at most one hyphen or apostrophe, neither
  word a title, credential or suffix, the first not a name particle. "Dr. Jane Doe", "Jane Doe MD, PhD" and "John
  A. Smith" are split; "Maria De La Cruz", "Smith, John", other word counts, a period or digit left in a word, all
  capitals (a file-name order puts the last name first) and a credential-like word in another case ("Anh Do") are
  left for the practice. The rule reads a setting the practice typed, not note content, and uses string methods
  only.

### 4. Only a note ready for review is asked about

`addenda._askable_note` reads the note with its row locked and, after the existing refusals, answers 409 `this
note is not open for review` unless the note is `ready`. Approval locks the same row, so whichever comes first
decides.

### 5. Room on the plan is counted under the practice's row lock

`plan_limits.ensure_user_room` and `ensure_provider_room` lock the practice row (`FOR NO KEY UPDATE`, which does
not block the foreign-key checks of rows that point at the practice) before they count, so a second add waits for
the first to commit and counts it. The lock reads the practice's plan, seats and organization billing again, so
the limit compared is the one the lock holds, and the provider check takes the lock for every add, even on a plan
without a provider limit. Callers that take the per-email advisory lock take it first, as before. Saving a provider
locks the provider's row before the practice row, the order `provider_removal.remove_provider` uses, so making a
provider active again and removing it at once cannot deadlock.

## Consequences

- Migration 0069 must run before this code serves. It adds four nullable columns and reads every provider once.
- A practice that left combined billing before this release has no `organization_pays_until`, so the rest of its
  copied period stays unbilled unless HQ sets the day.
- Providers the migration could not split, and every provider added or imported later without the last and first
  name, hold their claims at Missing information until an admin sets them under More.
- Adds to one practice wait on each other for the length of one add.

Code: `backend/app/services/organization_billing.py`, `plan_limits.py`, `chart_usage.py`, `hq_organizations.py`,
`upload_dates.py`, `uploads.py`, `audit_uploads.py`, `practice_setup.py`, `claim_inputs.py`, `claim_readiness.py`,
`claim_assembly.py`, `claim_837.py`, `claim_837_check.py`, `addenda.py`,
`backend/alembic/versions/0069_organization_pays_until_and_provider_names.py`,
`frontend/src/features/setup/ProviderMoreFields.tsx`, `frontend/src/features/upload/components/PlanPanel.tsx`,
`FilePlacementCells.tsx`.
Tests: `backend/tests/api/test_leaving_combined_billing.py`, `test_upload_service_dates.py`,
`test_provider_names.py`, `test_billing_summary.py`, `test_plan_limits.py`, `test_provider_lock_order.py`,
`backend/tests/services/test_upload_grouping.py`, `test_claim_readiness.py`, `test_claim_837.py`,
`test_claim_837_check.py`, `backend/tests/migrations/test_0069_organization_pays_until_and_provider_names.py`.
