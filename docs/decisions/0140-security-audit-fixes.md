# 0140 Rules from the 17 December security review

Date: 2026-12-17

Amended by [0156](0156-sign-in-that-does-not-strand-people.md): the limited session of people with only
invitations is also what a person with no practice left gets.

## Context

A review of sign-in, practice isolation, uploads, webhooks and provider links on 17 December listed rules the API
did not yet hold. This record states each rule now enforced and where it lives.

## Decision

### API docs only in development

The API serves its docs page (`/api/docs`) and its schema (`/api/openapi.json`) only when `APP_ENVIRONMENT` is
`development` (`main.api_docs`). Elsewhere both answer 404. The schema the frontend builds on is still written by
`tools/export_openapi.py` from `app.openapi()`, which does not need the route.

### Request size

Every request body has a ceiling, enforced in one place: FastAPI's own body limit, set on the app
(`max_body_size`, 1 MB) and raised per route with the route decorator's `max_body_size`. A request whose
`Content-Length` is over its route's ceiling gets 413 before any of it is read; a body sent without a length is
counted as it arrives and stopped with 413 once it passes the ceiling. Each larger ceiling comes from the limit
the route's own validation already applies (`api/body_limits.py`), with a 64 KB envelope for the form or JSON
around it:

| Route | Ceiling |
|---|---|
| everything else, the billing webhooks included | 1 MB |
| `POST /api/uploads`, `POST /api/uploads/preview` | 100 MB (`UPLOAD_REQUEST_MB`, unchanged) |
| `POST /api/audits/{id}/coder-levels` | 2 MB and the envelope (unchanged) |
| `POST /api/notes/{id}/document`, `POST /api/billing/acknowledgments`, `POST /api/remittances` | `MAX_UPLOAD_MB` (40 MB) and the envelope |
| `POST /api/signature/drafts`, `/api/my-notes/signature/drafts`, `/api/respond/signature/drafts` | the longest image data URL (`MAX_IMAGE_DATA_CHARS`) and the envelope |
| `POST /api/providers/import`, `POST /api/practice/charges/import` | 6 bytes for each of the 500,000 characters of the CSV field, and the envelope |
| `POST /api/practice/sso/metadata`, `POST /api/organizations/{id}/sso/metadata` | 6 bytes for each of the 1,000,000 characters of the XML field, and the envelope |
| `POST /api/auth/saml/{id}/acs` | 3 bytes for each of the 1,400,000 encoded characters (`MAX_ENCODED_CHARS`), and the envelope |

Six bytes is the most one character takes in JSON as a browser writes it (a control character as `\u001f`, any
other as UTF-8, at most four), and three the most a base64 character takes in a form post (`%2B`), so a body the
route's validation accepts is not refused for its size. The edge in front of the API keeps its own limits; this
is the API's.

### Provider links end with the provider

A provider link, its code and its session serve only an active, not removed provider of a practice that is
`trial` or `active`. `core.deps.provider_works_at` reads the provider and the practice by primary key on every
`/api/respond` request and on `open`, `code` and `verify`; otherwise the link answers 404 "this link is not valid"
and a provider token 401 "verification expired", renewal included. Making a provider inactive or removing them
(`provider_removal.end_provider_access`, used by both) ends their sign-in, forgets their intake folders as before,
cancels their open requests (each `cancelled provider request` in the access log, "the provider is no longer
active") and revokes their remembered devices. Answered requests are not changed; their link opens again only if
the provider is made active again, and then asks for a code.

### Organization admins always use two-step

[0086](0086-organization-only-sign-in.md) requires two-step of organization admins. That now holds whatever
practice a session lands in: `services.two_step.two_step_required` is true for HQ, a role in the practice's
`mfa_roles`, and any person with a live admin membership of an active organization. Sign-in asks for the code (or
its setup) when it is true and the person has not passed two-step; a refresh of a session that passed neither
Bodha's two-step nor the identity provider's (`idp_two_step`) answers 401 "sign in again"; a practice switch asks
for the code. The organization routes (`_organization_admin`, `_billing_admin`, and through them the
organization's single sign-on and domain routes) also refuse, with 401 "sign in again with two-step verification",
a session that passed neither, so a person made an organization admin during such a session cannot use the role
before signing in again.

### Access tokens are bound to their session

An access token now carries its session's id (`sid`). `core.deps.session_actor` reads that session by primary key
on every request, one more lookup beside the account and membership it already read, and answers 401 when the
session is missing, signed out, revoked, expired, of another person, or now holds another practice than the token
names. A tab whose session another tab switched to another practice, or signed out, can no longer act until it
refreshes; what the refreshed tab then shows is the browser's part. `Actor.two_step` records whether the session
passed two-step (`users.mfa_enabled`, or `sessions.idp_two_step`). Tokens issued before this change carry no
session and answer 401 once, after which the client refreshes as it does when a token expires.

### Sign-in services vouch for the email

[0026](0026-self-serve-sign-up.md) trusted a Yahoo email unless Yahoo said it was unverified. A Yahoo ID token now
counts only with `email_verified` true, the rule Google tokens already follow; a token without the claim is
refused with "This Yahoo account has no verified email".

Microsoft keeps its rule: a work or school account's email counts only with `xms_edov` true, and a personal
Microsoft account (tenant `9188040d-6c67-4c5b-b112-36a304b66dad`) is trusted by its tenant. Microsoft's
optional-claims reference does not list `xms_edov` among the claims personal accounts carry (its user type is
blank, and the page says consumer accounts support only the claims marked there), so requiring it of personal
accounts could end Microsoft sign-in for all of them. The app registration's optional claims `email` and
`xms_edov` are in DEPLOY.md, and OPERATIONS.md says what to check when the message appears.

### Emails that staff trigger are limited

Team invites, resent invites, password resets an admin sends, provider sign-in invites and resends, and the email
an organization admin's **Add person** sends each count against two `services.rate_limits` rules before anything
else happens in the request: `TEAM_EMAILS_PER_SENDER`, 100 an hour for the sending practice (or organization),
and `TEAM_EMAILS_PER_RECIPIENT`, 10 a day for the address. A refused request answers 429 "Too many attempts. Try
again in N minutes." and sends nothing. A refused or failed request still counts, as every rule here does.
Inviting and removing people over and over is limited by the same count, because each invite counts whether or
not the person is removed afterwards. 100 an hour leaves room for a large practice's first day of invitations,
which the invite dialog sends one by one; a practice that reaches it waits for the hour to pass. The longest window
of any rule is now a day, so `rate_events` rows are purged after a day instead of an hour. HQ's emails are not
limited.

### Free and disposable email domains

A domain claim verified by a link to `admin@` (or the other admin mailboxes) of the domain offers joins and routes
the domain's sign-in to single sign-on, so a domain whose admin mailboxes anyone can open must not be claimable.
The hand list `PUBLIC_EMAIL_DOMAINS` held about 55 services. `services.email_domains` now also reads a vendored
copy of [microlinkhq/free-email-domains](https://github.com/microlinkhq/free-email-domains) (MIT; 34,629 free and
disposable services at commit `711d31d9`, with its licence beside it), checked against its manifest's SHA-256
when first read. A domain is public when it or any domain it belongs to is on either list: it cannot be claimed,
offers no join, never routes to single sign-on and cannot be allowed whole for email intake. An existing claim
of such a domain stays in the table but does nothing, because joins and routing check the same lists when used.
`tools/vendor_free_email_domains.py` rebuilds the copy from a downloaded `domains.json` and `LICENSE.md`,
refusing any entry that is not a lower-case domain.

Requiring a DNS TXT record before a claim may route sign-in or offer joins was considered and not done now. It
would take the mailbox route away from practices without access to their DNS, and keeping today's mailbox-verified
claims working until re-verified needs a new column and a re-verification flow. With both lists refused, the
mailbox route remains for domains whose admin mailboxes belong to the domain's owner; a service missing from both
lists is the remaining case, and the list is refreshed from upstream as it grows.

### Practices invite; people accept

[0037](0037-multi-practice-membership.md) added an existing account to a practice at once. Adding a person to a
practice now always makes an `invited` membership (`memberships.invite_to`), and only the person makes it
`active`:

- An existing account, active or still pending, is emailed to accept or decline on its Account page. `GET
  /api/auth/invitations` lists the open invitations of open practices; `POST /api/auth/invitations/{practice_id}/accept`
  makes that one membership active and switches into the practice, asking for two-step when the practice does;
  `.../decline` ends it. The practice's access log records a decline as the system, with the name the inviter
  typed and the role, and no address or device.
- A set-password link names the practice that sent it (`user_tokens.practice_id`). Choosing a password accepts
  that invitation alone and signs in there; invitations from other practices stay pending. Migration 0064 binds
  each unused link of a person invited by exactly one practice to that practice; a link it cannot bind accepts
  nothing, and the person accepts on the Account page.
- Google, Microsoft and Yahoo sign-ins accept no invitation. Single sign-on accepts the invitation of the practice
  whose verified domain routed the sign-in, also for an account that is already active, since that practice's
  identity provider vouches for the person; no other.
- A person whose only standing is invitations signs in to an `invitee` session (`core.deps.INVITEE_ACCESS`), which
  opens the account routes and nothing of a practice. An organization admin keeps the organization session.
- The practice sees the name its inviter typed (`practice_memberships.invited_name`) until the person joins. An
  account that already exists keeps its own name. A pending account takes its name from the sign-in service, else
  from the invitation its link accepts, else from the one name its inviters typed, else from its email.
- Until the person joins, the practice's Team list shows no two-step status or last activity (`mfa_enabled` and
  `last_active_at` are null), resetting their two-step or password answers 409 "this person has not accepted the
  invitation yet", blocking answers 409 (the invitation is removed instead), notes cannot be assigned to them (404,
  as for a stranger), their sign-in events are not copied to its access log, the invitation does not count as
  another practice when the practice they work in resets their two-step, and a link they used before never
  marks the invitation as expired.
- Provider sign-in invites and approved join requests follow the same rule. HQ creating a practice with its
  admin, HQ appointing a practice admin and an organization admin's own **Get access** still add the person at
  once (`memberships.enrol`): HQ or the person themselves acts, not another practice.

## Consequences

- Nobody opens the docs page on a deployed site; a developer runs the API with `APP_ENVIRONMENT=development` or
  reads `frontend/openapi.json`.
- A route that comes to take a larger body names its ceiling in its decorator, from the limit its validation
  applies; without one it keeps the 1 MB default.
- `MAX_UPLOAD_MB` is read when the API starts, as before; the file routes' ceiling follows it after a restart.
- A person added to another practice works there only after accepting; seats still count the invitation.
- A pending account invited by several practices before 0064 accepts each invitation on its Account page.

Code: `backend/app/main.py`, `backend/app/api/body_limits.py`, `backend/app/core/deps.py`,
`backend/app/services/provider_links.py`, `provider_removal.py`, `provider_devices.py`, `two_step.py`, `auth.py`,
`practice_switch.py`, `backend/app/api/routes/organizations.py`, `backend/app/adapters/oidc_providers.py`, `backend/app/services/email_domains.py` and its data in
`backend/app/services/data/`, `tools/vendor_free_email_domains.py`, `rate_limits.py`, `team.py`, `provider_accounts.py`,
`organization_people.py`, `memberships.py`, `identity_sign_in.py`, `sso_sign_in.py`, `assignment.py`, `attention.py`,
`auth_events.py`, `backend/app/api/routes/memberships.py`, `team.py`,
`backend/alembic/versions/0064_invitations_per_practice.py`, `frontend/src/features/invitations/`,
`frontend/src/lib/api/invitations.ts`, `frontend/src/lib/roles.ts`.
Tests: `backend/tests/api/test_api_docs.py`, `test_request_size_limits.py`, `test_providers_who_leave.py`,
`test_organization_admin_two_step.py`, `test_session_bound_tokens.py`, `test_oidc_id_tokens.py`, `backend/tests/services/test_email_domains.py`, `test_team_email_limits.py`,
`test_practice_invitations.py`, `backend/tests/migrations/test_0064_invitations_per_practice.py`,
`frontend/src/features/invitations/__tests__/InvitationsPanel.test.tsx`, `frontend/src/lib/__tests__/inviteeAccess.test.ts`.

Amended by [0153](0153-limits-on-reading-files-and-requests.md) (2026-12-22): large routes check the sign-in before the body, and X12 files have a limit of their own.
