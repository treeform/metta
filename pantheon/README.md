# Pantheon Surface

`pantheon` is one of the six Vibeservatory surfaces (embedded by Observatory).

## Canonical Host Path

- `https://vibeservatory.softmax-research.net/pantheon`

## Frontend

- Canonical route implementation lives in this folder (`pantheon/`).
- Route entrypoints:
  - `pantheon/src/app/page.tsx`
  - `pantheon/src/app/v0/page.tsx`
- Browser requests go through the shared same-origin Vibeservatory proxy path (`/api/vibeservatory`).
- `NEXT_PUBLIC_PROFILE_API_BASE_URL` configures that proxy target for local/standalone runs.
- Trajectory bundle exporter lives in `pantheon/exporter.py`.

## Backend (Vibeservatory)

- Canonical API route: `/pantheon/v1/stories`
- Backend implementation: `vibeservatory/backend/dashboard_backend/pantheon/router.py`

## Generating Story Bundles

The backend reads file-backed stories from `outputs/pantheon/stories.json` when present.

Generate a bundle from trajectory analysis with:

```bash
uv run python -m pantheon.exporter \
  --policy cog_cyborg.policy.semantic_cog.MettagridSemanticPolicy \
  --mission machina_1 \
  --steps 1000 \
  --output-root outputs/pantheon
```

## Deployment Model

- No standalone deploy/chart/workflow.
- Built into the shared Vibeservatory frontend image and proxied by `dashboard`.
- `softmax.com/observatory` is a separate service that embeds this surface via iframe.
