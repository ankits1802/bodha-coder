# 0123 Google Drive in the browser, and project rules for a bulk audit

Date: 2026-12-14

The Google token and folder parts are superseded by [0132](0132-lasting-drive-connection-and-folders.md): the
server now holds a sealed Drive grant and folders can be picked again.

Context: on the call of 14 December Dr A K asked to start a bulk audit from a Google Drive folder ("The Google Picker
opens on Drive; the coder opens the folder and selects its notes"), promised to the client for testing the next day,
and to let coders tell Bodha what to look for in a project ("Project rules: to explore"). Bodha keeps PHI out of any
service it has no agreement for, and a Google token in our server would make Bodha a holder of the practice's whole
Drive access.

## Choice: Google Drive

### The file transfer happens in the browser

- **No Google token reaches the server.** The browser asks Google for a token, opens the Picker, downloads the picked
  files from the Drive API and builds `File` objects with the Drive name and the PDF or Word type. They go to the
  upload's own `addFiles`, so page one, the checks, the project's codes and sending are the same as for a chosen
  folder. The token lives only in the promise chain of one pick; it is never stored, logged or sent to `/api`.
  Rejected: a server-side Drive pull (a stored refresh token per person, a Drive scope Google classes as restricted,
  and PHI arriving by a second path) and Google's newer `drive-picker-element` web component (a new dependency for a
  dialog the two scripts already give).
- **The sign-in client is reused.** The token client uses the OAuth client that already serves Continue with Google
  (`GOOGLE_CLIENT_ID`); its consent screen gains the `drive.file` scope. `include_granted_scopes` is false, so the
  token carries `drive.file` alone, and a token without it (the person unticked it) counts as a cancel.
- **Settings.** `GOOGLE_PICKER_API_KEY` (a browser key, held as the Secrets Manager entry
  `bodha/staging/google-picker-api-key`, which the owner creates by hand and tofu only reads) and
  `GOOGLE_PICKER_APP_ID` (the Cloud project number, digits only; a plain tfvar). `GET /api/config/picker` answers
  `{picker: {client_id, api_key, app_id}}` to every role that uploads, or `{picker: null}` while any of the three
  is blank, and the button is not drawn (a named model, as every JSON answer has). The key is public by nature, as every Picker page shows it to the browser; its protection is
  its API and website restrictions.
- **Both upload screens.** Google Drive is a secondary button before Choose folder and Choose files on a project's
  Notes panel (New project and Upload more) and before Choose files or Add files on Upload notes. It is its own
  component (`DriveButton`) beside the native `FilePicker` rather than a third `PickerKind`, because it needs the
  settings, a token, a dialog and a progress state that a file input does not.
- **Scripts load on demand.** `https://apis.google.com/js/api.js` and `https://accounts.google.com/gsi/client` are
  added when the pointer reaches the button or it takes focus, and at the latest on the press, so the Google window
  opens within the press's user activation. They are added by our own nonce-trusted code, which `'strict-dynamic'`
  lets run; each script element asks for `strict-origin-when-cross-origin`, as the Google Identity Services setup
  page recommends for loading `gsi/client`. The site-wide `Referrer-Policy` moves from `no-referrer` to
  `strict-origin-when-cross-origin`, so Google sees only `https://www.bodhaai.co` (never a path or query) and the
  Picker key's website restriction can match it; our own pages still get the full address.

### What the Picker shows and what is fetched

- Two `DocsView`s on `ViewId.DOCS` in list mode (thumbnails need a broader scope): My Drive, and one with
  `setEnableDrives(true)` for shared drives. `Feature.SUPPORT_DRIVES` is deprecated in the reference and not used.
  Both show folders (`setIncludeFolders`), allow a folder to be picked (`setSelectFolderEnabled`) and list PDF, Word
  (`.docx`) and folders only (`setMimeTypes`). `Feature.MULTISELECT_ENABLED`, `setAppId` (the project number),
  `setDeveloperKey`, `setOAuthToken` and `setOrigin(window.location.origin)` complete it. Only `picked` acts;
  `cancel` and closing the Google window (`popup_closed`) change nothing; `popup_failed_to_open` says the window could
  not open.
- Each picked PDF or Word file is fetched with `GET https://www.googleapis.com/drive/v3/files/{id}?alt=media&supportsAllDrives=true`
  and `Authorization: Bearer`, four at a time, with `credentials: "omit"` and no referrer, and the screen says
  "Fetching 12 of 48 from Google Drive" with a progress bar. A file Google refuses (401, 403), cannot find (404) or
  that fails otherwise is named with the reason; the rest go on. A name without `.pdf` or `.docx` gets the suffix of
  its type.
- **Folders.** A picked folder is listed with `files.list`, `q='<id>' in parents and trashed = false`,
  `supportsAllDrives` and `includeItemsFromAllDrives`. Its PDF and Word files are fetched as above and listed in the
  project as the folder "Google Drive · Adam charts" (files picked one by one as "Google Drive"), through the same
  `webkitRelativePath` the folder chooser gives. Google Docs, Sheets and other `application/vnd.google-apps.*` files
  are skipped by type before any download ("Google Docs file, not PDF or Word"), any other file as "Not PDF or Word",
  and a folder inside it as "Folder inside the folder". A folder that lists nothing, or whose listing Google refuses,
  says "Open the folder and select its files: Adam charts".
- **What a folder pick grants is not documented.** Google's scope page says only that `drive.file` reaches files
  "that you open with an app or that the user shares with an app while using the Google Picker API"; neither it nor
  the Picker pages say whether picking a folder shares the files inside it. Developer reports say it does not. So the
  folder listing is tried and, when it is empty, the screen asks for the files themselves, which always works.

### The content security policy

The policy names these hosts and nothing broader (no wildcard, nothing under `img-src`):

| Directive | Added | Source |
|---|---|---|
| `script-src` | `https://apis.google.com`, `https://accounts.google.com/gsi/client` | the Picker guide loads `apis.google.com/js/api.js`; the GIS setup page names `gsi/client` for `script-src`. With `'strict-dynamic'` browsers that support it ignore these hosts and run the scripts because our code adds them; the hosts serve older browsers |
| `frame-src` (new; frames fell back to `default-src 'self'`) | `'self'`, `https://docs.google.com`, `https://accounts.google.com/gsi/` | the Picker guide: the Picker "renders in an iframe hosted on docs.google.com"; the GIS setup page names `accounts.google.com/gsi/` for `frame-src` |
| `connect-src` | `https://www.googleapis.com`, `https://accounts.google.com/gsi/` | the Drive download guide and `files.list`; the GIS setup page names `accounts.google.com/gsi/` for `connect-src` |

Inferred rather than documented: that the Picker's own images and styles load inside its docs.google.com frame (so
`img-src` and `style-src` need nothing), and that `alt=media` answers from `www.googleapis.com` without a redirect to
another host (the guide's curl example passes `-L`). Google Workspace's sample policy for its Picker element also
lists `drive.google.com`, the bare `accounts.google.com` in `frame-src` and `*.googleusercontent.com` in `img-src`;
these are left out until a live test shows a blocked request.

### Sources (read 14 Dec 2026)

- Picker for web apps: https://developers.google.com/workspace/drive/picker/guides/web-picker
- Picker reference: https://developers.google.com/workspace/drive/picker/reference and its pages
  `picker.pickerbuilder`, `picker.docsview`, `picker.feature` (`SUPPORT_DRIVES` deprecated), `picker.action`,
  `picker.responseobject`, `picker.documentobject`
- Token model: https://developers.google.com/identity/oauth2/web/guides/use-token-model and
  https://developers.google.com/identity/oauth2/web/reference/js-reference (`error_callback`, `popup_closed`,
  `include_granted_scopes`, `hasGrantedAllScopes`)
- GIS setup, CSP and Referrer-Policy: https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid
- Drive scopes: https://developers.google.com/workspace/drive/api/guides/api-specific-auth (`drive.file` is
  non-sensitive and per file)
- Downloads: https://developers.google.com/workspace/drive/api/guides/manage-downloads
- Shared drives: https://developers.google.com/workspace/drive/api/guides/enable-shareddrives
- Search: https://developers.google.com/workspace/drive/api/guides/search-files
- Google Workspace's sample policy: the README of `@googleworkspace/drive-picker-element` 0.7.3

## What follows

- The owner enables the Picker and Drive APIs, creates the key (Picker API only; websites
  `https://www.bodhaai.co/*` and `https://docs.google.com/*`, which the Picker guide requires or the Picker says
  "API developer key is invalid"), adds `https://www.bodhaai.co` as an Authorized JavaScript origin and `drive.file`
  to the consent screen, stores the key and sets `google_picker_app_id` ([OPERATIONS](../OPERATIONS.md#google-drive-set-up-the-picker)).
- To check on the first live pick: the Google window opens and returns; the Picker frame loads under the policy and
  `Referrer-Policy: strict-origin-when-cross-origin`; the download answers from `www.googleapis.com`; and what a picked folder lists.
- Downloaded notes are held in the browser's memory until they are sent, where a chosen folder's files stay on disk;
  a pick of thousands of notes is better made as several picks, or from a Drive folder synced to the computer with
  Choose folder.

## Choice: project rules

### Who runs a bulk audit

Coders now create, fill, close and report on bulk audits, as Dr A K asked: `AUDITORS` is the approvers (admin, coder,
compliance), so every project route, Upload more and the rules accept a coder, and the web's `audit` area follows.
Insights' Visit levels stays with admins and compliance under its own name, `VISIT_LEVEL_READERS` and the `visitLevels`
area, because it reads the practice's regular work. This replaces [0113](0113-bulk-audit.md)'s "admins and compliance
manage projects".

### A fixed catalogue, judged without the model

- **Kinds.** `ros_minimal`; `exam_systems_below {count}`; `exam_vitals_only {systems}`; `billed_code_in {codes}`;
  `required_element_absent {element}`; `all_of {rule_ids}` (two to five rules of the project that are not combined
  themselves). `codes.project_rules` holds the kinds, each kind's settings (`checked_params`, which refuses anything
  else), the twelve organ systems of the 1997 exam guidelines and the required elements Bodha can name.
- **Judged by code.** A rule holds on a note by `codes.documentation.measure_documentation(text)` (another change of
  14 December; this one reads only its `ros_minimal`, `exam_count` and `vitals_only_systems`), the note's billed
  codes and the required elements its audit marked absent. A note without readable text is judged on codes and
  elements only; a combined rule whose part is gone does not hold. Nothing here asks the model.
- **When.** When a project note is read (`analysis._keep_read`), against the approved rules; and across every read
  note of the project when a rule is approved, edited or removed. Hits are stored (`audit_rule_hits`) so the project
  counts them per rule and filters its notes by one (`?rule=`).
- **Records.** A rule is proposed, approved or removed, never deleted; editing returns it to proposed. Who approved,
  edited and removed it and when are kept, and the access log records each change.

### Turning words into rules

`POST /api/audits/{id}/rules/draft {text}` cuts the coder's words into numbered sentences and sends them to the model
inside a fenced JSON block marked as untrusted data, under a system instruction that says so. The answer may hold only
part numbers, the kinds, the systems, the elements and the codes written in the request or chosen for the project (all
enums), and, for a part no kind covers, a reason from two (`not_recorded`, `outside_records`). Bodha shows the
coder's own sentence beside each rule and each unmapped part, so nothing the model writes is shown as text, and every
item outside these lists is dropped. The call goes through the API's own text model (`adapters.text_models`: Gemini,
or a refusal on the demo backend), and its tokens and cost are kept on the draft (`audit_rule_drafts`, append only)
priced by the same `PriceBook` as an analysis. Rejected: letting the model write rule text or patterns (an injection
path, and nothing a coder can approve with certainty).

### What follows for rules

- Migration 0051 ([OPERATIONS](../OPERATIONS.md#migration-0051-project-rules)); its `down_revision` is 0050.
- The exam system names must match the names `measure_documentation` gives (compared in lower case, with spaces and
  punctuation as underscores).
- HQ Spend and Costly notes do not count draft costs yet; they are in `audit_rule_drafts`.
- Judging a whole project again runs in the request; on a project of thousands of notes Approve is slow until it
  moves to the worker.
- `Permissions-Policy` allows the microphone to this site only (`microphone=(self)`) for Dictate, which uses the
  browser's Web Speech API and is shown only where the browser has it. Chrome sends dictated audio to its own speech
  service; the words come back into the box like typed text.

## Amended 2026-12-15

A rule draft sent with its answer format was refused by Gemini's server (HTTP 400, "too many states for serving"), even after the format passed the Google library's own check. Bodha then retried without the format and the free-text answer lost the rules. The draft format now carries no numeric bounds and no list limits (`without_bounds` in `app/ai/schema.py`); Bodha still applies those limits itself when it reads the answer. A live call with the release image on 15 December answered in 7 to 9 seconds with the expected rules, and CI now checks that no draft format carries a bound.

Context: a review of Google Drive before the first observed live pick found that a picked folder could bring in only
some of its notes without a word, that a Picker which never loads held the button for good, and that no failure
reached the team. This amends "What the Picker shows and what is fetched" and "Folders" above.

- **A folder cannot be picked.** Under `drive.file` picking a folder grants nothing inside it: `files.list` answered
  only the children already shared with Bodha, so a folder of 40 notes picked before and 25 new ones brought in 40,
  and the warning fired only for an empty listing. Both views now use `setSelectFolderEnabled(false)` and keep
  `setIncludeFolders(true)` with the folder type in `setMimeTypes` (the reference does not say folders still show
  without it), so a folder opens and its files are selected, several at once. `files.list`, the folder's name in the
  project, "Folder inside the folder" and "Open the folder and select its files" are gone. Every file arrives as
  `Google Drive/<name>`, so a project lists the one folder "Google Drive"; a "/" or "\" in a Drive name becomes "-",
  so "Patient 12/14.pdf" no longer invents the folder "Patient 12".
- **The Picker no longer holds the button.** A Picker whose frame is blocked never calls back. The button is pending
  while the scripts load and the Google window is open, returns to its earlier state as soon as `setVisible(true)`
  has run, and is pending again only once `picked` arrives and the files are fetched. Pressing it while a Picker is
  open hides and disposes that Picker (`dispose()`), whose pick then counts as a cancel; a new token and Picker
  follow, and an answer from the old Picker is ignored. Each Google script has 20 seconds, as `gapi.load('picker')`
  already had; a script that fails or times out is taken out of the page, so the next press adds it again.
- **Failures are reported.** A failed open, a failed Picker, each distinct cause of a failed download and a failed
  `GET /api/config/picker` go to `reportError` as a new error named `GoogleDrive <type> [status]`: the type from a
  closed list (our own error names, `TypeError`, `AbortError`; otherwise `Error`), the status only when the error
  carries an HTTP one. The scrubber keeps an exception's type and redacts its message, so no token, file name or
  content can leave. Cancelling, closing the Google window and refusing access are not failures.
- **Rate limits are retried.** A 429, any 5xx, and a 403 whose JSON error lists `userRateLimitExceeded` or
  `rateLimitExceeded` (Drive's error guide, which asks for exponential backoff for all of them) are asked again after
  1, 2 and 4 seconds, through the upload's own `withRetries` with a Drive `RetryPolicy`. A rate limit that outlasts
  the four tries reads "Google Drive is busy, try again", a 5xx "Could not be fetched from Google Drive", any other
  403 still "Google Drive refused access". Only the status and that flag are kept from Google's answer.
- **The Picker settings stand alone.** A failing `GET /api/config/picker` no longer fails Upload notes, New project
  and Upload more: the button is not drawn and the failure is reported.
- **Size before download.** The Picker's `sizeBytes` (documented on `DocumentObject`; no `picker.Document` key names
  it, so the field is read by name, as a number or a string of digits) is compared with `max_file_mb` by the rule a
  chosen file follows (`isOverLimit`). A larger file is skipped as "Too large to upload" without being fetched; a
  file without a size is fetched and the upload's own check refuses it.
- **The security page** (version 1.4) no longer says pages load no third-party scripts: Google's sign-in and Picker
  scripts load only on the upload screens when Google Drive is set up.
- **Still open until a live pick.** Whether Google's own overlay leaves the button reachable when the Picker frame
  fails (if it does not, only a reload frees the page); a Google window that never calls back and a download that
  stalls still hold the button pending, since neither has a time limit. The order of loading the scripts and
  opening the Google window, and the policy's hosts, wait for that run too.

The documentation-measure rules follow [0121](0121-billed-code-from-the-note-and-documentation-measures.md#the-ros-and-exam-measures):
exam system names are compared exactly as `measure_documentation` gives them and `checked_params` stores them (the
lower-case-and-underscores comparison above never matched `hematologic/lymphatic` or `allergic/immunologic`);
`exam_systems_below` does not hold when Bodha found no exam (`exam_count` None) and holds on an exam the note
defers; and `ros_minimal` reads "Review of systems names one system or none" and holds on a review of systems of at
most one system, never on a note without one, which `required_element_absent` checks. Hits already stored keep
the earlier judgement until the project is judged again.

### Google Drive after its first live open, 15 December

The owner opened the Picker on production for the first time and found that folders known to hold documents looked
empty, and that the Picker's top edge sat above the window.

- **Every file shows; only notes can be selected.** Each view had `setMimeTypes` limited to PDF, Word and folders, so
  a folder of Google Docs (a Meet folder's notes, or Word files Drive converted on upload), scans or anything else
  listed nothing. The views now set no MIME types, so a folder lists all it holds, and the builder's
  `setSelectableMimeTypes` allows PDF, Word and Google Docs, so the rest show greyed out.
- **Google Docs come in as Word.** A picked Google Docs file is fetched with `files.export` as Word (`drive.file`
  covers a file the user picked; Drive exports up to 10 MB), named with `.docx`, and read like any Word note. Other
  Google files are still skipped, now as "Google file, not a document".
- **Three labelled tabs.** My Drive (`setParent('root')`, folders included), Shared with me (`setOwnedByMe(false)`,
  which the reference says not to combine with `setIncludeFolders`) and Shared drives (`setEnableDrives(true)`,
  folders included), each in list mode, with the title Choose visit notes. `setLabel`, `setParent`, `setOwnedByMe`,
  `setTitle` and `setSelectableMimeTypes` were checked on the live `google.picker` the same day.
- **The page holds still.** Google places the Picker for the window as it opens and leaves it there; the upload page
  scrolled under it by 157 px, carrying its top out of sight. The page's own scrolling is now off from the moment
  the Picker is built until it answers, is closed, or fails to build, and comes back if the upload screen goes while
  the Picker is open, which also closes it.
- **A Google Docs file is always Word.** Its type decides, not its name: a Google Docs file named `scan.pdf` comes in
  as `scan.pdf.docx`.

### Project rules after the review of 15 December

Context: a clinical customer's rules failed silently, and an adversarial review of project rules found combined rules
judged on parts that were never approved, drafts that could quietly check less than the coder asked, rechecks racing
note reads, element names matched by substring, and silent paths in the browser. No migration: every change fits the
tables of 0051.

- **Combined rules.** A combined rule reads its parts among the project's rules that are not removed, so approving the
  combined rule alone is enough and a proposed part flags nothing on its own (the list counts it as neither approved
  nor to approve and names it Part of a combined rule). Removing a part while a combined rule names it answers 409;
  remove the combined rule first. Editing a part returns it to proposed and the combined rule follows the new
  settings. A combined rule whose parts are missing, removed or themselves combined holds on no note.
- **Drafts never narrow the request.** Each proposal is read at the position the model gave it, so `combines` (counted
  from 0, as the prompt now says) points at the rule the model meant even when an earlier proposal is refused. A
  proposal that lacks its kind's setting (a count, systems, codes, an element, or two distinct parts), names a part or
  a code Bodha did not offer, or combines a refused proposal voids every proposal of its sentence, and the sentence
  comes back `incomplete`; a proposal that names no part voids them all. Those checks are made when Bodha reads the
  answer, never as bounds in the answer format, which Gemini's server refuses. A range of codes ("99212-99215") is
  written out, its known codes only, when its ends are fewer than 20 apart; a request naming more than 40 codes is
  refused before the model is asked. Sentences are split after a full stop unless it ends "e.g.", "Dr." and the like; a sentence over
  500 characters is cut at words into pieces, and sentences past the twentieth come back `not_sent`.
- **Required elements by name or head.** An audit's element matches an element when its name, lower-cased and without
  asides in brackets, is the element's name or starts with it ("Plan (interventions, follow-up)" is the plan; "Follow-up
  plan" is not). The model is told which kinds of note check each element. The note kind is not stored, so a rule
  counts per note the notes whose audit did not check its element, shown as "Not checked on 3 notes" beside the
  notes it flags instead of counting them as clear.
- **One lock order.** A read of a project note takes the project's rules lock (a transaction advisory lock) before it
  locks the note; approving, editing or removing a rule takes the same lock before the rule's row. Hits are inserted
  with `ON CONFLICT DO NOTHING`.
- **Rechecks set-based, in the request.** Judging a project again loads the read, not voided notes, their current
  texts and billed codes in a fixed handful of queries and inserts hits a thousand at a time. Judging 500 synthetic
  notes of 9 KB took 0.22 s on a laptop (`measure_documentation` and the rules), so a 500-note project is bounded
  by those queries, not by the note count; it was not timed against the production database. Moving it to the
  worker would need a queue table, so a migration; it stays in the request until a measured project says
  otherwise. Counts exclude voided notes.
- **Text model limits.** A draft's model call uses its own limits (`TEXT_MODEL_TIMEOUT_SECONDS`, default 40, at most
  50; `TEXT_MODEL_THINKING_BUDGET`, default 1024), one attempt and no retry without the answer format, inside a
  45-second deadline, so it answers well inside CloudFront's 60 s; a timeout answers "try again". No transaction is
  held across the call. The same words sent to the same project within two minutes answer the rules already proposed, unless one of
  them was removed since;
  a send that reached the model while the first was answered is kept in the ledger with `repeat_of` and proposes
  nothing.
- **Closed projects** show their rules; drafting, approving, editing and removing answer 409.
- **In the browser.** While one rule action runs the others are disabled; dictation names why it stopped; words past
  2,000 characters stay in the box with a note to shorten them; the request and the unmapped parts survive closing
  the New project drawer; once Rules creates the project, the address becomes the project's Upload more, so a reload
  or a return finds it instead of making another; a project whose rules fail to load says so with Try again.
