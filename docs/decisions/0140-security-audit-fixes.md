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

## Consequences

- Nobody opens the docs page on a deployed site; a developer runs the API with `APP_ENVIRONMENT=development` or
  reads `frontend/openapi.json`.

Code: `backend/app/main.py`.
Tests: `backend/tests/api/test_api_docs.py`.
