# 0144 Data layer, note review, queue, session and search fixes from the audit of 17 December

Date: 2026-12-17

## Context

The whole-codebase audit of 17 December, and its second round on security and jobs, found faults in the
browser's data layer, note review, the review queue, the session and search: polling that stopped or ran
in hidden tabs, cached lists that went stale, an approval that could go ahead after a decision failed to
save, a note left waiting after a read, actions run twice from the keyboard, a queue place lost between
notes, idle sign-out decided by one tab, typed patient names and birth dates in addresses, and remembered
filters shared across practices. This record keeps the calls those fixes made.

It amends [0024](0024-ergonomics-pass.md) and [0129](0129-visit-month-and-week-folders.md), whose remembered
filters were kept per person; [0038](0038-seven-year-retention-and-tamper-evidence.md), whose access log took
the patient name and birth date in `GET /api/access-log`; [0042](0042-inbox-upload-matching-queue-views-hq-page.md),
whose HQ search was `GET /api/hq/search`; [0049](0049-synthetic-gold-set.md), whose loader looked a case up
with `GET /api/search`; and [0145](0145-upload-audit-hq-and-setup-fixes.md), whose last consequence left the
round panel's Approve N notes primary beside Approve all.

## Decision

### Data on screen

- **A failed reload keeps the last good data.** A polled page shows a quiet error with Try again over the
  data it had and keeps polling. A poll tick is skipped while the tab is hidden or while the last read is
  still running, a read nobody waits for is aborted, and a read started before an entry changed never
  overwrites it.
- **A saved change is seen everywhere at once.** Screens that share a cached list read the newest copy any
  of them read. Setup forgets the payor and provider lists when it saves, and the payor menu shows the
  server's refusal.

### Note review

- **Approve waits for every decision to save.** Approve, compliance Confirm and Keep go ahead only when every
  decision save has succeeded and no earlier failure is on screen. A failed save reads the note again from
  the server; the screen never goes back to an older copy. The fix stays in the browser, so approval,
  findings and routing on the server are unchanged.
- **A note being read is checked, not reopened.** While the open note is queued or read, note review asks
  `GET /api/notes/{id}/state` every 5 seconds and loads the note once the read ends. The state route answers
  the status only, so it writes no access-log row; opening the note still writes `opened note`.
- **One run per action.** An action started again while its first run is going is ignored, so a held key or
  a double press runs it once.
- **The queue's place travels with the note.** Links from the queue carry the page, every filter and the sort
  (`lib/queuePlace.ts`); note review asks for its order with them, steps from one page into the next, and
  the way back returns to the same place. A void takes the note out of the order and goes back there. The
  audit also asked that a restored address merge in remembered keys it does not name. That is not done:
  the way back now names every key, and an address naming fewer, such as Today's lane link, still means
  that view alone, as 0129 decided.

### Session and tabs

- **Idle time counts use in any tab.** Tabs share their last use over the `bodha-session` BroadcastChannel,
  and a sign-out, by hand or for inactivity, sends every tab to sign-in together.
- **A tab never acts for another person or practice.** A tab that learns the session now holds another
  person or practice reloads, and a refresh that answers for another reloads the tab without sending the
  refused request again. If the person stays on a page that asks before leaving, the reload does not
  happen and the refused request fails after five seconds with "Reload this tab", still unsent. Refresh
  and sign-out run one tab at a time under a Web Lock, and the in-memory cache empties when the person or
  practice changes. A tab that holds a session and is refused a refresh asks once more a second later,
  because a practice switch or an invitation accepted in another tab can replace the refresh cookie while
  the first request is on its way; a second refusal sends it to sign-in, and a tab with no session yet goes
  there at once.

### Queue

- **Remembered filters are kept per practice and person** (`bodha.<screen>.<practice id>.<user id>`), and the
  queue lets go of a provider filter whose provider the practice no longer lists.
- **The queue uses the shared pager** with the list's total, keeps Previous on an empty page, and steps back
  to the last page with notes.
- **One primary in a sampled level group.** In the Approve lane filtered to Level correct or Billed lower, the
  passed sample's Approve N notes is the primary while no row is ticked, and Approve all is secondary beside
  it; once rows are ticked the selection bar's Approve N is the primary, as 0145 decided for the queue header.
  This replaces 0145's last consequence.

### Typed patient text stays out of addresses

- **Text typed to find a patient travels in a POST body.** The search palette (`POST /api/search`), HQ search
  (`POST /api/hq/search`), the access log's patient and birth-date filters (`POST /api/access-log/search`)
  and the queue's Search (`POST /api/notes/search`, `/api/notes/folders/search`,
  `/api/notes/batches/search`, with the same filters and roles as their GETs) never put it in an address.
  The GET routes for search answer 405, and the queue and access-log GETs refuse a `q`, `search`, `patient`
  or `birth_date` parameter with 422.
- **The tab holds the queue's search text** in memory (`lib/queueSearch.ts`) for the session, never in the
  address or local storage, and lets it go when another person or practice holds the session. A note opened
  from a searched queue carries only `searched=1`, and asks for its order with the held text. An older link
  that carried the text loses it.
- **The sign-in page's `next` drops** `q`, `search`, `patient`, `born` and `birth_date`.
- **A test walks every GET route** and fails if one declares a typed-text parameter. HQ activity's `search` is
  the one exception: it searches staff and platform activity, not patients, and belongs to the HQ fixes
  of 0145.

### Smaller fixes

- Hiding the plan banner hides that banner's kind only, for the practice and person, until the next day.
- A provider's Other answer is read by the stored answer word (`lib/questionAnswers.ts`), shared with the
  provider page, never by the screen's copy.
- The note search and HQ search share one search dialog and search box (`components/shared/search-dialog`).
- Helpers no screen used are gone, and note links are built with `notePath`.

## Consequences

- The API changes: `GET /api/notes/{id}/state` is new; `POST /api/search`, `POST /api/hq/search`,
  `POST /api/access-log/search` and the three queue search routes are new; `GET /api/search` and
  `GET /api/hq/search` are gone, and the queue and access-log GETs no longer take typed text. The generated
  types are refreshed with them.
- While a release rolls out, a tab still on the old web build gets 405 or 422 from search until it reloads.
- Load-balancer access logs written before this release can still hold typed names and birth dates until
  they expire. DEPLOY.md says to keep such logs in a bucket handled as PHI or leave them off until then.
- No migration and no prompt change.
