# 0132 A lasting Google Drive connection, and folders

Date: 2026-12-16

Amended by [0157](0157-provider-contact-changes-and-who-sees-what.md): a connection ends when the person
leaves the practice or the practice closes.

Context: a Google Drive token from the browser's token client lasts one hour, so a pick of thousands of notes stopped
part way, and each pick asked Google again. The owner asked for a connection made once per practice that lasts, for
the Picker and the downloads to take short tokens from the server and renew them before they expire, and for whole
folders to be picked again. This supersedes [0123](0123-google-drive-and-project-rules.md)'s "No Google token
reaches the server" and its 15 December amendment "A folder cannot be picked".

## Choice: the server holds the lasting grant

### Connecting once

- **The code model, in a popup.** The browser calls `google.accounts.oauth2.initCodeClient` with the sign-in client
  (`GOOGLE_CLIENT_ID`), `scope: drive.file`, `include_granted_scopes: false` and `ux_mode: "popup"`, then
  `requestCode()`. The popup is the only consent. A code whose `scope` lacks `drive.file` (the person unticked it),
  `popup_closed` and `access_denied` count as a cancel; `popup_failed_to_open` says the window could not open.
- **The redirect address is the page's origin.** The code from a popup must be exchanged with a `redirect_uri`.
  Google's current guides for the code model, its JavaScript reference and the web-server guide all say that in popup
  mode it is "the exact origin of the calling page (e.g. https://www.example.com) without a path or trailing slash",
  the default the library itself sends. The value `postmessage` appears only in the older `oauth2client` and community
  code. So `Settings.drive_redirect_uri` is the scheme and host of `APP_URL` (`https://www.bodhaai.co`), and
  `GOOGLE_DRIVE_REDIRECT_URI` overrides it (for example with `postmessage`) without a code change if the first live
  connection answers `redirect_uri_mismatch`, which the adapter names apart from every other refusal. OpenTofu's
  `google_drive_redirect_uri` (empty by default) puts it in the api task's environment.
- **The exchange.** `POST /api/drive/connection {code}` sends the code, the client id, `GOOGLE_CLIENT_SECRET` and
  the redirect address to `https://oauth2.googleapis.com/token`. A grant without `drive.file` is refused (422). The
  Google account is read with the new access token from Drive's `about.get`
  (`fields=user(emailAddress,permissionId)`), which `drive.file` allows, so no email scope is added: the email is
  shown, the `permissionId` names the account (`google_subject`).
- **No lasting token.** Google sends a refresh token only on the first consent for this client. When none comes back:
  if this person already holds a live connection for the same Google account (in this or another practice), its
  token is kept (sealed again). Otherwise, if anyone else holds a live connection for that Google account (any person,
  any practice), the answer is 409 `drive_account_in_use`, "That Google account is already connected by another
  person", and nothing is revoked: revoking the new token would end Google's whole grant for this client and that
  account, and with it the other person's refresh token. Only when no live row uses the account is the new access
  token revoked, which drops Google's grant, and the answer is 409 `drive_consent_again`, so the next Connect shows
  Google's consent and returns a refresh token. Another person's token is never borrowed. (Amended 16 December: the
  first version revoked whenever this person held no row, which ended another person's connection to the same account.)
- **Cross-site requests.** Google suggests an `X-Requested-With` header on the code endpoint for popup mode. Bodha's
  API takes the session from the `Authorization` header, which another site cannot send, so nothing more is needed.

### Storing and using it

- **Sealed.** The refresh token is sealed with `core.secret_box.SecretBox` (Fernet, `v1:` prefix) under the new
  setting `DRIVE_TOKEN_ENCRYPTION_KEY`, a comma list so keys rotate; a token sealed under an older key is sealed again
  under the newest when it is next used. It is never answered, logged or written to the access log.
- **`drive_connections`** (migration 0053): `id`, `created_at`, `practice_id`, `user_id`, `sealed_refresh_token`
  (null once ended), `scope`, `google_email`, `google_subject`, `last_used_at`, `revoked_at`, `revoked_reason`
  (`disconnected`, `replaced`, `refused`). At most one live connection per person per practice (a unique index where
  `revoked_at` is null); a token is held exactly while the row is live and a reason exactly once it ended (checks).
  Rows are never deleted (the purge of a practice removes them); the identity columns are written once; the runtime
  role may update only the token, `last_used_at` and the revocation.
- **Endpoints**, for every role that uploads, each about the signed-in person in the current practice:
  `GET /api/drive/connection` (`{connected, email}`), `POST` (connect), `DELETE` (disconnect, answers
  `{connected: false}`) and `GET /api/drive/connection/access-token` (`{access_token, expires_in}`, a fresh one-hour
  token from the refresh token; API answers are never stored by the browser). Connecting and disconnecting are
  written to the access log with the Google email.
- **Google ends the grant.** When the refresh answers `invalid_grant` (revoked by the person, expired, or unused for
  six months) the row is marked revoked (`refused`, the token cleared, the access log told) and the answer is 409
  `drive_not_connected`; the browser then shows Connect Google Drive. A network failure or Google 5xx is 503.
- **Disconnect** revokes the refresh token at `https://oauth2.googleapis.com/revoke` (the token in the form body,
  never in the address) and marks the row revoked with the token cleared. Revoking ends Google's whole grant for this
  client and Google account, including its consent to Continue with Google; so the token is revoked at Google only
  when no other live connection, of anyone, uses the same Google account, and is otherwise only forgotten here.
- **The button waits for its settings.** `GET /api/config/picker` answers the Picker only when the three Picker
  settings, `GOOGLE_CLIENT_SECRET` and a valid `DRIVE_TOKEN_ENCRYPTION_KEY` are all set. There is no fallback to the
  browser token client.
- Rejected: `postmessage` as the default (not in Google's current pages); the token client renewed silently (it
  opens a window and still needs a press every hour); a second OAuth client for Drive (a second consent screen to
  verify, and the Picker already uses the sign-in client); storing access tokens (they last an hour).

### Tokens in the browser

`lib/googleDrive/driveTokens.ts` `DriveTokens` holds the current access token and when to renew it: five minutes
before `expires_in` ends. Every Drive request asks it for a token; one mint serves every request waiting at once. A
401 from Drive forgets that token and the request is sent once more with a new one. A `drive_not_connected` answer
is kept, so no further mints are tried, and the screen shows Connect Google Drive. The Picker is built with the token
of the moment; the four download lanes ask before each file, so a run of thousands of files renews as it goes.

## Choice: folders

- **Folders can be picked.** My Drive and Shared drives show folders (`setIncludeFolders(true)`) and every view,
  Shared with me included, lets one be selected (`setSelectFolderEnabled(true)`); the folder type joins
  `setSelectableMimeTypes`. Shared with me still does not call `setIncludeFolders`, as the reference asks.
- **Listing.** Each picked folder is first asked where it sits, `files.get` with `fields=driveId` and
  `supportsAllDrives` (the Picker's document names no shared drive), then listed with `files.list`,
  `q='<id>' in parents and trashed = false`, `fields=nextPageToken,incompleteSearch,files(id,name,mimeType,size)`,
  `pageSize=1000` and `supportsAllDrives`, in its own corpus: `corpora=user` for a folder of My Drive or Shared with
  me, `corpora=drive&driveId=<shared drive>` with `includeItemsFromAllDrives` for a folder of a shared drive. Every
  folder inside it is listed the same way, in the same drive, each once. `corpora=allDrives`, used at first, may leave
  results out and says so only through `incompleteSearch`, which was not asked for; Google's reference advises `user`
  or `drive` instead. A page answering `incompleteSearch: true` makes its folder refused like a listing Google refuses,
  and so does a folder whose place Google will not give. Rate limits and 5xx are asked again after 1, 2 and 4
  seconds. The screen says "Listing 1,240 files…" as pages arrive. (Amended 16 December.)
- **What is taken** is decided by Drive's `mimeType` alone, compared with a set: PDF, Word (`.docx`) and Google Docs.
  The upload accepts no pictures (`NOTE_TYPES` is PDF and Word), so none are taken. Everything else is named as "Not
  PDF, Word or Google Docs" (the earlier "Google file, not a document" is folded into it, since telling them apart
  meant matching the type's prefix). Google Docs are still exported as Word, as decided on 15 December, though the
  request said PDF; the Word export keeps the text a reader needs and the upload reads Word.
- **Paths.** A folder's files arrive as `<folder>/<inner folders>/<name>`, the shape the folder chooser gives, so a
  project lists them by folder exactly as a chosen folder; files picked one by one stay `Google Drive/<name>`, and
  files picked inside a reopened folder take that folder's name. A "/" or "\" in a Drive name becomes "-".
- **Never skipped silently.** A folder whose listing Google refuses (403, 404, or a 5xx that outlasts the retries), or
  that lists no files at all, reads "<folder> · Open the folder and select its files" with Open folder, which opens the
  Picker inside it (one view, `setParent(<id>)`). A folder that listed files reads "<folder> · 1,240 files" with the
  same Open folder, because under `drive.file` a listing may hold only the files Bodha was given before (0123's
  15 December finding: 40 of 65); the count lets the coder see a short folder and select the rest.
- **The 10 MB export limit.** A Google Docs file Drive will not export (403 `exportSizeLimitExceeded`) is named as
  "<name> · Over Google's 10 MB export limit", also when more than five files failed, and is not sent to the error
  reports.

### Sources (read 16 Dec 2026)

- Code model: https://developers.google.com/identity/oauth2/web/guides/use-code-model and
  https://developers.google.com/identity/oauth2/web/reference/js-reference (`CodeClientConfig`, `redirect_uri`,
  `ux_mode`, `error_callback`)
- Web server flow, refresh and revocation: https://developers.google.com/identity/protocols/oauth2/web-server
- Refresh token expiry: https://developers.google.com/identity/protocols/oauth2#expiration
- Drive `about.get`: https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get
- Drive `files.list` and search: https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list and
  https://developers.google.com/workspace/drive/api/guides/search-files
- Export limits: https://developers.google.com/workspace/drive/api/guides/manage-downloads
- Picker folder selection: https://developers.google.com/workspace/drive/picker/reference/picker.docsview

## What follows

- The owner adds the secret `DRIVE_TOKEN_ENCRYPTION_KEY` to the api task and checks that `GOOGLE_CLIENT_SECRET` is
  set there ([OPERATIONS](../OPERATIONS.md#google-drive-set-up-the-picker)); until both are, the button is not drawn.
- While the Google app's publishing status is **Testing**, Google ends a refresh token after 7 days and every person
  connects again; once it is **In production**, a token lasts until it is revoked or unused for 6 months. Publishing
  the app is the owner's step.
- To check on the first live connection: the exchange succeeds with the page's origin (else set
  `google_drive_redirect_uri = "postmessage"` in `production.auto.tfvars` and apply, which puts
  `GOOGLE_DRIVE_REDIRECT_URI` in the api task), what a picked folder lists, and a run that crosses the hour.
- Downloaded notes are still held in the browser's memory until sent; a folder of many thousands of notes is better
  sent in several picks.

Amended by [0154](0154-outside-connections-mail-and-trials.md) (2026-12-22): removing a person, leaving, or connecting another account ends the unused grant at Google.
