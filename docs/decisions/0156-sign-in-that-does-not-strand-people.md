# 0156 Sign-in that does not strand people

Date: 2026-12-22

Amended by [0169](0169-single-sign-on-opens-only-its-owners-practices.md): "required" single sign-on binds
the practices of its owner; a person who also works elsewhere keeps their own sign-in there.
Amended 2026-12-23 by [0179](0179-what-a-session-proves-and-reaches.md): the first set-up of two-step ends every other session too,
and so does being taken off break-glass.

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

Setting a password saves it first and signs in after. When the sign-in is refused (the plan has ended, the practice is
closed), the answer is 403 `password_saved` with the reason, and the page says the password is saved and links to
sign-in instead of offering a new link.

"Forgot password" for someone who must use single sign-on now sends an email that says so, with the sign-in page and
no reset link. The answer to the request stays the same for every address. This amends
[0061](0061-saml-single-sign-on.md), which sent nothing.

### Turning on "required" single sign-on

Saving settings that require single sign-on for a domain for the first time ends the sessions, in the owner's
practices, of members with an address at that domain, so a session begun with a password does not outlast the rule
(`services.sso_sessions.end_covered_sessions`). The admin who saves and the break-glass admins stay signed in.
People who already signed in through the identity provider sign in once more, because a session does not say how it
began. Test sign-in now says whether an account exists only for an address at one of the owner's own domains.

### A new phone

A recovery code can now set up a new phone. On the recovery-code step, **Set up a new phone** sends the code to
`POST /api/auth/mfa/new-phone`, which uses it up and answers a setup step whose signed token says it is for a new
phone. The setup secret comes from that token and is stored only when a code from the new phone verifies
(`services/two_step_sign_in.py`), so the old phone keeps working if the person stops half way. Finishing gives ten new
recovery codes, stops the old ones and ends every other session.

An admin still cannot reset two-step for someone who also works elsewhere or belongs to an organization
([0037](0037-multi-practice-membership.md), [0140](0140-security-audit-fixes.md)), and nobody could for HQ. Support
now has `python -m app.scripts.clear_two_step`, run after identifying the person (OPERATIONS). It turns two-step off,
stops the recovery codes, ends the sessions and is recorded as Bodha support in the access log of each practice the
person has joined and in HQ activity.

### A renewal the browser never received

A page that closes or loses its connection while the session is renewed leaves the browser with the refresh token that
was just replaced, and the next page then asked the person to sign in. The token just replaced now works for 60 more
seconds (`services/refresh_tokens.py`, `sessions.previous_hash` and `rotated_at`, migration 0073), for a renewal and for
a practice switch. Each token's successor is derived from it with the server's key, so sending the old one again gives
the same new token instead of another, and requests that cross each other all end with the one current token. The 60
seconds run from the first replacement and are not extended by using the old token.

The session itself decides everything else: it answers for the practice it is in now, and a signed-out, revoked, expired
or idle session refuses both tokens. Signing out, listing devices and signing out other devices know the session by
either token. A token replaced twice does not work.

### The inactivity time a practice chose

The browser's timer runs only while a tab is open. The server now applies the practice's own `idle_minutes` to a
renewal as well (`refresh_tokens.past_practice_limit`), so a browser closed and opened later asks for a sign-in. The
server learns of use only from renewals, so it allows the chosen time and 15 minutes more, the life of an access token,
and a page being used renews the session at most every 5 minutes (`lib/session/keepAlive.ts`) where a practice chose
less than 7 days. The default of 7 days is unchanged ([0063](0063-longer-sign-in.md)).

### Many people at one internet address

A sign-in that succeeds no longer counts towards the 30 per address in 15 minutes, for a password, a sign-in service
or single sign-on (`rate_limits.forgive`), so a busy office is not locked out. Refused attempts count as before, and so
does every attempt towards the 10 per email. When single sign-on cannot be looked up because of too many attempts the
sign-in page says so.

### The first sign-in with a sign-in service

The first Google, Microsoft or Yahoo sign-in to an account already in use emails the person that it can now be used.

### Accepting an invitation

An invitation to a practice whose plan has ended stays open when the person cannot enter, instead of being used up.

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

### Links from an email

A page opened from an email (`/set-password`, `/respond`, `/verify-domain`, the join page) takes the token out of the
address and now also keeps it in the tab's `sessionStorage`, under that page's path, so a reload, or a phone that drops
the tab while the person fetches a code, does not lose the link. It is removed once the link is used or refused, and
goes with the tab. A second link pasted into the same tab opens (`hooks/useLinkToken.ts`).

This is an exception to keeping credentials out of storage that scripts can read. It is limited to links the person
already holds in their mailbox. A provider's link still asks for a code. Sign-in results, two-step tokens, access
tokens and test results are never stored: `/sign-in` and the single sign-on test keep `useFragmentToken`, which holds
the fragment in memory only.
