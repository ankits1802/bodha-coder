# 0164 A test claim file leaves its claims ready to send

Date: 2026-12-22

Amends [0051](0051-clearinghouse-837p.md).

## Context

Practices are told to start with a test connection (ISA15 `T`). Notes in a test file were marked exported like any
others, so they were not offered again after the change to production.

## Decision

A test file is stored, delivered and listed as before. Its notes stay approved and ready, and `claim_states` reads
production files only. Replies to a test file show on the file.

## Consequences

- A practice may send the same claims in several test files, then in the production file.
- Notes marked exported by an earlier test file keep that status until a person exports them again.
- The check for files whose delivery was not confirmed ([0159](0159-frontend-robustness-and-data-behaviour.md)) sees
  production files only, so a test file is never recorded as sent by it.
