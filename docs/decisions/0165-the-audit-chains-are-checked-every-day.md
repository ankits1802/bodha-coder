# 0165 The audit chains are checked every day against heads kept outside the database

Date: 2026-12-22

Amends [0038](0038-seven-year-retention-and-tamper-evidence.md).

## Context

The hash chains were checked only when someone at HQ asked, and the only record of a chain's head was in the same
database.

## Decision

- **Daily check** (`services/audit_heads.py`). The worker verifies every chain once a day and stores each chain's head
  sequence and hash as `archives/audit-heads/{day}.json` in the documents bucket, whose Object Lock keeps it.
- **Comparison.** The entry at each head kept on the last checked day must still be there with the same hash. Entries
  the access log purge removed, and chains of a purged practice, are excepted.
- **Alarms.** The metric `BodhaCoder/BrokenAuditChains` raises `audit-chain-broken` above zero, and
  `audit-check-silent` when no check ran for two days. The log line names chains and problems, no entry's content.

## Consequences

- A chain rewritten between two checks is found at the next one, up to a day later.
- The alarms are applied after the release that writes the metric, or `audit-check-silent` starts in alarm.
