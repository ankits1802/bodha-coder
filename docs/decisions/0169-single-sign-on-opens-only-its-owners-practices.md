# 0169 Single sign-on opens only the practices of its owner

Date: 2026-12-22

Amends [0061](0061-saml-single-sign-on.md) and [0156](0156-sign-in-that-does-not-strand-people.md).

Amended 2026-12-23 by [0179](0179-what-a-session-proves-and-reaches.md): the reach also holds for leaving, declining, devices and
setting up two-step.

## Context

A person has one account for every practice they work in. An identity provider speaks for the practice or
organization that set it up, and for nobody else, yet a session it started was an ordinary session.

## Decision

- **A session keeps the connection that started it** (`sessions.sso_connection_id`, migration 0078; the two-step
  token carries it too). `services/sign_in_reach.py` says what a sign-in opens: with a connection, the practices and
  the organization that own it; with a person's own password, Google, Microsoft or Yahoo, everything except the owner
  of a connection that requires single sign-on for their email.
- **Where it holds.** Landing, two-step, renewing a session, switching practice, accepting an invitation, starting
  another practice and the organization pages. A session outside its reach answers 403 `own_sign_in_required`, or
  `sso_required` when the practice needs single sign-on.
- **Who is let in.** Single sign-on needs an active place, an open invitation or an organization admin's place at the
  owner; otherwise it answers `no_practice`.
- **"Required" binds the owner's practices.** A person who also works elsewhere keeps their own sign-in for the
  other practices. A wrong password answers `sso_required`, as it does for everyone the requirement covers.
  Break-glass admins are unchanged.
- **Only DNS.** A connection takes only domains verified with a DNS record.
- **A removed connection opens nothing.** Its sessions end at their next renewal, within one access token's life.

## Consequences

- A person who works for two owners signs in once for each.
- Sessions from before the release have no connection and count as the person's own sign-in.
- The person sees the refusal's message and signs out themselves.
