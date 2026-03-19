# Profile Surface

`profile` is one of the six Vibeservatory surfaces embedded by Observatory. The canonical standalone frontend code
currently lives in `dashboard/`.

## Canonical Host Path

- `https://vibeservatory.softmax-research.net/profile`

## Frontend

- Canonical frontend package path: `dashboard/`
- Main route entrypoint: `dashboard/src/app/page.tsx`

## Backend (Vibeservatory)

- Canonical API route: `/profile/v1/policies/versions/default/data`
- Backend implementation path: `vibeservatory/backend/dashboard_backend/policy_dashboard/router.py`

## Deployment Model

- No standalone deploy/chart/workflow
- Served via the shared Vibeservatory frontend deployment
- `softmax.com/observatory` embeds this surface via iframe
