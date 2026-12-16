# 0140 Rules from the 17 December security review

Date: 2026-12-17

## Context

A review of sign-in, practice isolation, uploads, webhooks and provider links on 17 December listed rules the API
did not yet hold. This record states each rule now enforced and where it lives.

## Decision

### API docs only in development

The API serves its docs page (`/api/docs`) and its schema (`/api/openapi.json`) only when `APP_ENVIRONMENT` is
`development` (`main.api_docs`). Elsewhere both answer 404. The schema the frontend builds on is still written by
`tools/export_openapi.py` from `app.openapi()`, which does not need the route.

### Request size

Every request body has a ceiling, enforced in one place: FastAPI's own body limit, set on the app
(`max_body_size`, 1 MB) and raised per route with the route decorator's `max_body_size`. A request whose
`Content-Length` is over its route's ceiling gets 413 before any of it is read; a body sent without a length is
counted as it arrives and stopped with 413 once it passes the ceiling. Each larger ceiling comes from the limit
the route's own validation already applies (`api/body_limits.py`), with a 64 KB envelope for the form or JSON
around it:

| Route | Ceiling |
|---|---|
| everything else, the billing webhooks included | 1 MB |
| `POST /api/uploads`, `POST /api/uploads/preview` | 100 MB (`UPLOAD_REQUEST_MB`, unchanged) |
| `POST /api/audits/{id}/coder-levels` | 2 MB and the envelope (unchanged) |
| `POST /api/notes/{id}/document`, `POST /api/billing/acknowledgments`, `POST /api/remittances` | `MAX_UPLOAD_MB` (40 MB) and the envelope |
| `POST /api/signature/drafts`, `/api/my-notes/signature/drafts`, `/api/respond/signature/drafts` | the longest image data URL (`MAX_IMAGE_DATA_CHARS`) and the envelope |
| `POST /api/providers/import`, `POST /api/practice/charges/import` | 6 bytes for each of the 500,000 characters of the CSV field, and the envelope |
| `POST /api/practice/sso/metadata`, `POST /api/organizations/{id}/sso/metadata` | 6 bytes for each of the 1,000,000 characters of the XML field, and the envelope |
| `POST /api/auth/saml/{id}/acs` | 3 bytes for each of the 1,400,000 encoded characters (`MAX_ENCODED_CHARS`), and the envelope |

Six bytes is the most one character takes in JSON as a browser writes it (a control character as `\u001f`, any
other as UTF-8, at most four), and three the most a base64 character takes in a form post (`%2B`), so a body the
route's validation accepts is not refused for its size. The edge in front of the API keeps its own limits; this
is the API's.

## Consequences

- Nobody opens the docs page on a deployed site; a developer runs the API with `APP_ENVIRONMENT=development` or
  reads `frontend/openapi.json`.
- A route that comes to take a larger body names its ceiling in its decorator, from the limit its validation
  applies; without one it keeps the 1 MB default.
- `MAX_UPLOAD_MB` is read when the API starts, as before; the file routes' ceiling follows it after a restart.

Code: `backend/app/main.py`, `backend/app/api/body_limits.py`.
Tests: `backend/tests/api/test_api_docs.py`, `backend/tests/api/test_request_size_limits.py`.
