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
