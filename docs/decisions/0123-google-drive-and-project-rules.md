# 0123 Google Drive in the browser, and project rules for a bulk audit

Date: 2026-12-14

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
  `{client_id, api_key, app_id}` to every role that uploads, or `null` while any of the three is blank, and the
  button is not drawn. The key is public by nature, as every Picker page shows it to the browser; its protection is
  its API and website restrictions.
- **Both upload screens.** Google Drive is a secondary button before Choose folder and Choose files on a project's
  Notes panel (New project and Upload more) and before Choose files or Add files on Upload notes. It is its own
  component (`DriveButton`) beside the native `FilePicker` rather than a third `PickerKind`, because it needs the
  settings, a token, a dialog and a progress state that a file input does not.
- **Scripts load on demand.** `https://apis.google.com/js/api.js` and `https://accounts.google.com/gsi/client` are
  added when the pointer reaches the button or it takes focus, and at the latest on the press, so the Google window
  opens within the press's user activation. They are added by our own nonce-trusted code, which `'strict-dynamic'`
  lets run; each script element asks for `strict-origin-when-cross-origin`, as the Google Identity Services setup
  page recommends for loading `gsi/client`. The site-wide `Referrer-Policy: no-referrer` is unchanged.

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
  `Referrer-Policy: no-referrer`; the download answers from `www.googleapis.com`; and what a picked folder lists.
- Downloaded notes are held in the browser's memory until they are sent, where a chosen folder's files stay on disk;
  a pick of thousands of notes is better made as several picks, or from a Drive folder synced to the computer with
  Choose folder.
