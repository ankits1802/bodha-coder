# 0086 Organization admins sign in without a practice, and HQ can invite one by email

Date: 2026-12-05

Context: a session belonged to one practice (0037), so an organization admin signed in through a practice
membership (0044). 0057 let an organization admin with any role in one of the organization's practices keep
billing access after the plan ended. Two gaps were left, both of which the owner asked to close:

- An organization admin with no practice membership at all, or whose practices were all closed, ended or
  outside the organization with an ended plan, could not sign in.
- HQ could make only an existing practice account an organization admin (404 for a new email). A group's
  finance lead or operations director had to be added to a practice first, given a practice role they did
  not need, and then promoted.

## Choice

- **An organization-only session.** `core.deps.PracticeAccess` gains `standing_role`, the role of a session
  without a membership. `ORGANIZATION_ACCESS` (no practice, role `organization`, `core.roles.ORGANIZATION_ROLE`)
  sits beside `HQ_ACCESS`. `practice_access(db, user, None)` answers it for a practice account that is a live
  admin of an active organization (`administers_organization`), and 401 `session ended` otherwise. Every
  request checks this again, so removing the admin or closing the organization ends the session at once.
- **Landing.** `memberships.landing_access` still prefers a practice the person can work in. Only when none
  allows the session does it fall back to the organization-only session; with no practice and no
  organization it refuses as before. Password, invite, reset, the sign-in services, single sign-on, refresh
  and the two-step steps all use it, so no route needed its own rule.
- **Nothing practice-scoped opens.** The access token carries `prc` empty and `rol` `organization`.
  `Actor.role` stays empty for such a session, so every `require(...)` refuses it (403), and `own_practice`
  refuses it too. The organization routes already check the organization membership and never read a
  practice. `Actor.access` gives `/api/auth/me` the session's role. A practice opens only after **Get
  access** (recorded and told to the practice's admins, 0044) and a switch.
- **Two-step is always required**, as for HQ (`core.roles.ALWAYS_TWO_STEP`). An organization admin can give
  themselves a role in any of the organization's practices, and practices require two-step of their admins
  by default.
- **Not billing-only.** The session has no practice whose plan could end. The organization's pages stay open
  after its plan ends: they hold no patient data, and the admin must be able to renew.
- **HQ invites by email.** `POST /api/hq/organizations/{id}/admins` takes `{name, email, reason}`. An
  existing practice account becomes an admin and gets the "You're an admin" email, as before. A new email
  becomes an `invited` practice account with no practice membership; its `users.role` is `viewer` and only
  fixes the realm. It gets the team set-password invite naming the organization, or the single sign-on
  invite where the domain requires it. A blocked account is refused (409), as is an email another realm uses
  when realms share one account space. The HQ admins list shows `status`, so an invite not yet accepted reads
  **Invited**, with **Resend invite** (`POST /api/hq/organizations/{id}/admins/{user_id}/resend-invite`,
  409 once the person has set a password, recorded as `organization admin invite resent`).
- **Web.** The role `organization` starts on its first organization (`homeFor`) and opens only those
  organizations' pages and the account page (`canOpenPath`): signed-in devices, recovery codes and
  appearance, which use `session_actor` and need no practice. The sidebar lists the organizations and names
  them under the brand, and the account menu offers **Account** and **Sign out**. HQ's two admin dialogs, for a practice and for an
  organization, now share `features/hq/AdminInviteDialog` (name, email, reason).

## Follows

- 0044's limit "an organization admin who holds no admin membership in any combined practice cannot sign in
  once the organization's plan has ended" no longer applies.
- The organization purge already deletes the accounts of people who belong to no practice and no other
  organization (`bodha_purge_organization`, 0044), which now includes these accounts. The practice purge
  already keeps an organization admin's account.
- Two follow-ups from the earlier reviews shipped with this record. The admin morning email (0084) lists
  invites that expired before the person joined, until the invite is sent again or removed; an invited
  membership holds a seat, so a forgotten one costs the practice. The copied-text catch-up (0083) keeps
  indexing for up to 2 minutes while it has a full backlog.
