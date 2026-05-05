# Observatory Backend

Backend API for https://observatory.softmax-research.net/

## Local Development

```bash
metta dev --help
```

## Mock Team Tournament (Development)

Use `teams-mock` to exercise tournament stage progression without episode-runner latency.

1. Enable mock seasons:

```bash
export ENABLE_MOCK_TOURNAMENTS=true
```

2. Start the local stack:

```bash
metta dev up
```

3. Open `teams-mock` in Observatory:

- Season page: `http://localhost:5173/tournament/teams-mock`
- Matches page: `http://localhost:5173/tournament/teams-mock/matches`

Notes:

- `teams-mock` writes real `Match` and `MatchPlayer` rows with synthetic scores.
- These matches have no backing job/episode artifacts.

### Starting a Fresh Mock Run

If a run is already in progress, roll the season to a new canonical version:

```bash
ENABLE_MOCK_TOURNAMENTS=true metta dev tournament roll-season teams-mock
```

For team seasons, roll creates a clean version with only the entry pool pre-created (it does not copy intermediate stage
pools from the prior version).

To carry active entrants into the new version:

```bash
ENABLE_MOCK_TOURNAMENTS=true metta dev tournament roll-season teams-mock --migrate-players
```

Version behavior:

- `teams-mock` resolves to the current canonical version.
- Older runs remain available as `teams-mock:vN` (example: `teams-mock:v1`).
- Version list endpoint: `/tournament/seasons/teams-mock/versions`.
- Submissions are only allowed to canonical (`teams-mock`), not `teams-mock:vN`.

## Bazel

```bash
# Smoke test: imports every external + intra-repo dep through the Bazel sandbox.
bazel test //app_backend/smoke_tests:test_imports

# Build the server py_binary.
bazel build //app_backend/src/metta/app_backend:server

# Run it (~10s import time, then binds 127.0.0.1:8000).
bazel run //app_backend/src/metta/app_backend:server
```

The `bazel run` binary starts Uvicorn but has no Postgres; routes that touch the
DB will 500. For a full stack, use `metta dev up` (the existing path) or bring
up Postgres separately (e.g. `docker run -d -p 5432:5432 -e
POSTGRES_PASSWORD=postgres postgres:16`) and then `bazel run`.

For workspace-wide bazel docs (architecture, adding bazel coverage to a new
package, tradeoffs, troubleshooting), see [`/BAZEL.md`](../BAZEL.md).

## Production

Deployed to EKS via Helm chart at `devops/charts/observatory-backend/`.

- Host: `api.observatory.softmax-research.net`
- Image built by `.github/workflows/deploy-observatory.yml`
- Database: RDS Postgres (credentials in k8s secret `observatory-backend-env`)
