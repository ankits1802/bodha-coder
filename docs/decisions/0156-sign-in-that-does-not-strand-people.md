# 0156 Sign-in that does not strand people

Date: 2026-12-22

## Context

A review of every sign-in path on 22 December found flows that work when nothing goes wrong and leave a person
stuck when something does. This record states each rule added and where it lives.

## Decision

### Passwords

A password is 10 characters to 72 bytes, the most bcrypt reads (`core.security.password_problem`). A longer one
is refused with a plain message before the link is used, so the same link takes a shorter one. At sign-in a longer
one is simply not correct. bcrypt has been 5.0.0 since the first release and never cut a password short, so no
stored password is affected. An email without an account, or an account without a password, costs the same check as
any other.

### A person with no practice left

Someone who left, was removed from, or saw the closing of their last practice still has an account. Signing in with
a password or Google, Microsoft or Yahoo now opens the limited session that people with only invitations have had
since [0140](0140-security-audit-fixes.md): `landing_access` ends with `INVITEE_ACCESS` instead of refusing. It
reaches the account routes and `POST /api/auth/practices`, never a practice's records, and the browser opens
`/account` and `/practices/new` for it. The email that answers a sign-up with a known address, "sign in and add the
practice", now works for them too.

Unchanged: a member of a practice that is closed or whose plan has ended is told so, and single sign-on still
refuses a person with neither a practice nor an invitation, since the identity provider speaks for a practice.

### The page a person was heading to

The sign-in page's `next` now survives Google, Microsoft, Yahoo and single sign-on, not only a password. The browser
sends it to the start route, the signed start cookie carries it, and the return to `/sign-in` has it again, also when
a code is asked for or a sign-in service is refused. Both ways use one rule for what may be carried
(`core.realms.same_site_path`): a path of this site, at most 512 characters, never under `/api/`.
