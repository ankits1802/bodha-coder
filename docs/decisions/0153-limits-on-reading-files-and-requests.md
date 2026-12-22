# 0153 Limits on reading files and requests

Date: 2026-12-22

Amends [0068](0068-word-notes.md), [0114](0114-note-size-assignment-and-cost-alert.md) and
[0140](0140-security-audit-fixes.md).

## Context

Word, PDF, mail and X12 files come from outside, and their size on disk says little about the work of reading them.
Reading one file must not hold up the others.

## Decision

**Files are opened in a process of their own.** `adapters.documents` hands each Word, PDF or mail file to a child
interpreter (`document_process.DocumentPool`, `DOCUMENT_PROCESSES` at once, 2 by default) that holds no setting and no
secret. A child that passes a limit is killed and the file is refused with its reason.

| Limit | Value | Why |
|---|---|---|
| Processor time | 45 s (Linux) | far more than the longest note a practice sends needs |
| Time on the clock | 180 s; on Windows, for development, the only time limit | a slow machine still finishes an honest file |
| Memory | 256 MB above the child's start (Linux); 640 MB for the attachments of a mail | the API task has 1 GB and the worker 2 GB |
| Pages | 2,000 | twice what the model may read |
| Text | 8,000,000 characters | twice what the model may read |
| One request's reading | 180 s in all | then 503, and the browser tries again |

A paragraph is split only past 20,000 characters or 500 lines, so an ordinary Word note gives the same PDF bytes, and
so the same checksum, as before.

**X12 files** (835, 999, 277CA) are at most 15 MB sent by hand, 250,000 segments and 100 elements a segment, and
are read one at a time in a thread of their own.

**The sign-in is checked before a large body is read.** A route that takes more than 1 MB checks the token first; the
body is then read and dropped, so the browser gets its 401. Upload forms hold at most 12 text fields of 256 KB in all
beside their files. An API process takes at most 512 connections (`--limit-concurrency`).

## Consequences

- `note_files.read_note_file` and `page_texts` are the only ways to open a note; nothing outside the adapters opens one.
- A file past a limit says "is too long to read", "takes too long to read" or "needs too much memory to read".
- The Linux limits are tested on CI only.
