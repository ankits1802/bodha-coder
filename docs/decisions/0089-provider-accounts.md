# 0089 Providers sign in to Bodha Assure

Date: 2026-12-06

Context: providers ignored the request emails (0082). The owner decided that a provider signs in like the
other roles and sees what needs them, and settled the choices below. A provider who has not been invited
keeps the emailed link exactly as before; retiring the link is a later decision.

## Choice

- **A seventh membership role.** `practice_memberships.role` gains `provider`, with `provider_id` naming the
  practice's `providers` row: a check keeps `(role = 'provider') = (provider_id IS NOT NULL)`, a foreign key
  on `(provider_id, practice_id)` to `providers (id, practice_id)` keeps the link inside the practice, and a
  partial unique index allows one live sign-in per provider. `users.role` accepts `provider` for an account
  created by the invite (it only fixes the realm, as in 0086). The models name `STAFF_MEMBER_ROLES` (the six
  roles before) and `PRACTICE_MEMBER_ROLES` (staff and provider).
- **Staff is the default, provider the exception.** `core.roles.STAFF_ROLES` is what "any practice member"
  meant until now: Today, uploads, the providers, payors and places lists, rounds, repeat-visit settings and
  usage timing take `STAFF_ROLES`; team invites, role changes, join approvals, organization "Get access",
  organization people and domain join roles accept staff roles only (the bodies are typed `StaffRole`, so a
  provider role answers 422). `PRACTICE_ROLES` (staff and provider) remains only where a provider truly
  belongs: the two-step policy and the role a session or membership reports. A provider reaches its notes
  (`/api/my-notes`, guarded by `core.deps.provider_account`), the inbox (`INBOX_READERS`) and its own account
  (devices, recovery codes, appearance, switching and leaving). `tests/api/test_provider_route_guards.py`
  lists every route a provider session can reach and fails when one is added. A provider never sees money,
  audit risk, compliance notes, coder comments, override reasons, the queue, uploads, billing, insights,
  settings or the team. The team list and every team action leave provider memberships out (404); they are
  managed from the provider. The inbox decides its audience by the notice: provider notices
  (`inbox.PROVIDER_NOTICES`) reach only provider memberships and every other notice only staff, so a notice
  meant for the team never reaches a provider even when a caller names one; reading applies the same rule,
  so someone who was once staff and now signs in as a provider never sees their old staff notices. Starting a new practice from a
  provider account is allowed, as for any account: it makes them admin of a new, empty practice and shows
  them nothing of this one.
- **Signing needs a recent sign-in.** Access tokens carry the moment the session signed in (`sin`); a provider
  account signs or answers a level request only within 12 hours of it (`deps.PROVIDER_SESSION_LIMIT`, the
  same limit as a verified link), else 403 `sign_in_again`. Each account statement stores the signing login
  (`provider_attestations.user_id`, required exactly when `via` is `account`) and each access-log row of an
  account names it. A practice whose plan has lapsed still lets its providers in, as their links do. HQ's
  "appoint admin" and team role changes refuse (409) a membership that is a provider sign-in, and the
  expired-invite count on Today counts staff only.
- **No seats.** `memberships.SEAT_HOLDING` excludes the provider role, so seats, the trial's user limit, HQ's
  and organizations' user counts and `/api/plan` ignore provider accounts. The plan's provider limit counts
  active providers as before.
- **Two-step by default.** New practices require two-step of `admin`, `compliance` and `provider`
  (`models.DEFAULT_TWO_STEP_ROLES`); the migration adds `provider` to every existing practice's policy. A
  practice can relax it in Settings, Security, like any role.
- **Invited from Settings, Providers.** "Invite to sign in" (`POST /api/providers/{id}/sign-in`) is offered for
  an active provider with an email and no sign-in. It finds or creates the practice account for that email,
  as team invites do, enrols it as `provider` with `provider_id`, and sends the team set-password invite (or
  "You've been added" to an existing active account). It is refused (409) when the email already signs in to
  the practice, by a staff membership or another provider. "Resend invite" (`.../sign-in/resend`) works while
  the invite is pending; "Remove sign-in" (`DELETE .../sign-in`) ends the membership and the person's sessions
  at the practice. Making the provider inactive or removing it (0087) ends the sign-in too. Each step is
  written to the practice's access log and to activity. A provider with a sign-in, even an ended one, is made
  inactive instead of removed, because the membership refers to it.
- **The provider's pages.** `/my-notes` lists Needs you (open questions and level requests addressed to this
  provider at this practice: visit date, patient line, what is asked, the deadline), Waiting (signed addenda
  whose note is not yet approved, exported or voided) and Done this month (notes of this provider grouped
  level correct whose date of service falls in the current month in the practice's time zone; informational,
  not a link). `/my-notes/{note_id}` shows the same request cards as the link, built by the same code, and a
  level request adds the visit-level rows (what the billed level needs, what the note shows, Met or Short and
  the quotes, from the request's own reading) without money, audit risk or the words upcoded and downcoded.
  The link keeps its page unchanged (`level_rows` is null there).
- **One set of services, two identities.** `core.deps.ProviderActor` gains `via` (`link` or `account`) and a
  null `link_id` for an account. `provider_account` builds it from a session whose membership is `provider`,
  refusing (403) when the provider is missing, inactive, removed or in another practice. `provider_session`,
  `provider_signing`, `level_changes`, attestations and sealing take either identity; for an account the
  session's requests are the open ones and the waiting ones instead of those its link named. The routes of
  both flows share `api.provider_replies`. Opening a note page counts as opening and verifying the link
  (`link_opened_at`, `verified_at`), so the asker sees **Opened and verified** for either path. Every access-log row of an account
  carries "signed in to Bodha Assure" in its detail, and `provider_attestations.via` records how each
  statement was signed; the sealed envelope is unchanged, so no seal schema moves.
- **A nudge instead of the link.** When the provider has an active account, `provider_messages.deliver_plan`
  writes a message with `via` `account` and no token (`token_hash` is null; a check ties the two) and sends
  "3 visit notes need you at {practice}" with one Sign in to Bodha Assure button to `/my-notes`; a text says
  the same. No link token and no code travel. The 09:00 bundle, the reminders, the at-once send of held
  requests and the 72-hour deadline are those of 0082. The same send puts "N notes need you" in the
  provider's inbox (`provider_requests`, payload `notes`, no note or patient).
- **HQ and organizations never grant it.** HQ appoints admins only and an organization admin's "Get access"
  and "Add person" accept staff roles only, so the provider role is only ever given by a practice admin's
  invite from the provider.

## Follows

- Migration 0036 (down from 0035) adds the column, checks, index and foreign key, widens the role and inbox
  kind checks, adds `via` to `provider_messages` (and to its write-once guard) and `provider_attestations`,
  adds `provider` to every two-step policy and makes the practice purge end provider memberships before it
  deletes the providers. The downgrade refuses once a provider account, account message, account statement
  or provider notice exists.
- A provider who loses their phone uses a recovery code, or an admin uses **Reset two-step** beside the
  provider's sign-in (`POST /api/providers/{id}/sign-in/reset-two-step`, the team's reset: refused when the
  person also belongs to another practice, ends every session and clears the recovery codes).
- A level request the provider answered from their account stays on its note page for 12 hours with its
  answer, as a link session keeps it, and answering it again is refused (409). A note page with nothing
  left for the provider answers 404; the page then says "Nothing on this note needs you now." with My
  notes beside it.
- The nudge links to `/my-notes?practice=<id>`; a person who works in several practices is switched to that
  practice before the page opens (`components/shared/session/practiceLink.ts`).
- Amends [0037](0037-multi-practice-membership.md) (a role beyond staff; seats count staff),
  [0044](0044-organizations-and-domain-join.md) ("Get access" never grants the provider role),
  [0064](0064-everyone-uploads.md) (every staff role uploads; providers do not) and
  [0082](0082-provider-requests-that-respect-the-provider.md) (a provider with an account is nudged to sign in
  instead of sent a link).

Amended by [0103](0103-small-items-of-6-december.md): admins see "Different sign-in email" on a provider's row when the account's email is not the row's.

Amended by [0106](0106-whats-missing-for-the-provider.md): the note page and the link lead with What's missing (`ProviderRequest.missing`, also on the link while `level_rows` stays null) and fold the questions; the nudge carries the deadline and what each visit day is missing.
