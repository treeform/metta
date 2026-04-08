# Diagnose Surface

`diagnose` is one of the six Vibeservatory surfaces (embedded by Observatory).

## Canonical Host Path

- `https://vibeservatory.softmax-research.net/diagnose`

## Frontend

- Canonical route implementation lives in this folder (`diagnose/`).
- Route entrypoints:
  - `diagnose/src/app/page.tsx`
  - `diagnose/src/app/[runId]/page.tsx`
- Browser requests go through the shared same-origin Vibeservatory proxy path (`/api/vibeservatory`).
- `NEXT_PUBLIC_PROFILE_API_BASE_URL` configures that proxy target for local/standalone runs.

## Backend (Vibeservatory)

- Canonical API route: `/diagnose/v1/runs`
- Backend implementation: `vibeservatory/backend/dashboard_backend/diagnose/router.py`

## Deployment Model

- No standalone deploy/chart/workflow.
- Built into the shared Vibeservatory frontend image and proxied by `dashboard`.
- `softmax.com/observatory` is a separate service that embeds this surface via iframe.
