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

## Bazel + uv2nix (experimental)

A parallel build path exposes app_backend
as Bazel targets backed by a uv2nix-produced Python closure. The Bazel targets
read from a nix-store Python env built by `nix build .#app-backend-pyenv`, not
from `.venv/` — so `bazel build`, `bazel test`, and `bazel run` don't require
`uv sync`, the editable venv, or Docker. The existing `metta dev` workflow is
unchanged, still default, and still uses `.venv/` as before.

Prereq: inside `nix develop` (the shellHook exports `NIX_LD`, which Bazel actions
inherit on NixOS).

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

Under the hood:

- `.#app-backend-pyenv` (flake output) — uv2nix-built Python env with app_backend's
  full transitive closure. `mettagrid` is substituted with its PyPI wheel because
  its custom `bazel_build` backend can't be invoked inside uv2nix's sandbox.
- `@app_backend_pyenv//:pyenv` (Bazel repo) — exposes the flake-built venv as a
  single `py_library` for Bazel targets to depend on.
- `//app_backend/src/metta/app_backend:{app_backend,server}` — py_library +
  py_binary over the source tree, with deps wired to `@app_backend_pyenv//:pyenv`.

### Tradeoffs

The experiment deliberately picked the smallest-surface-area choice at each
fork. They aren't all obviously correct for a full migration.

- **Single-blob Python library, not per-package.** Depending on
  `@app_backend_pyenv//:pyenv` puts *every* package in app_backend's transitive
  closure on `sys.path`, not just the ones you declared. The canonical
  `rules_python` pattern (`deps = [requirement("fastapi")]`) is unreachable
  here; there's no way to say "this target needs fastapi but not wandb". In
  exchange we skip enumerating ~200 per-package labels and never miss a
  transitive dep. Per-package granularity is doable as a follow-up (uv2nix
  exposes each package in its `pythonSet`), but would mean maintaining a list
  of package names and re-doing the Bazel plumbing.

- **mettagrid is the PyPI wheel, not a source build.** mettagrid's uv workspace
  entry uses a custom `bazel_build` backend (shells out to Bazel to compile the
  C++ extension), which uv2nix can't invoke. We substitute `mettagrid==0.25.4`
  from PyPI inside the closure. Consequence: the Bazel-built app_backend sees
  whatever mettagrid symbols exist in that released wheel — not necessarily
  HEAD. Verified once that every `from mettagrid.*` in app_backend resolves to
  a symbol that ships in 0.25.4; anyone adding a new mettagrid import should
  re-check, or bump the pinned wheel version.

- **Intra-repo deps (metta.common, cogames) come through the nix-store env, not
  as Bazel targets.** This is a consequence of basing the experiment on `main`
  (which has no Bazel py_libraries for those packages) rather than on
  `malcolmh/bazel-python` (which does). Editing `common/` or `cogames/` source
  does not incrementally rebuild through `bazel build //app_backend/...` — the
  closure has to be rebuilt with `nix build`. For rapid cross-package iteration,
  the editable `metta dev` path is still faster.

- **A team using both paths ends up with two Python environments on disk.**
  If contributors keep running `metta dev` alongside `bazel`, there's `.venv/`
  (editable, from `uv sync`) *and* `/nix/store/.../app-backend-env` (from
  `nix build .#app-backend-pyenv`). Both read the same `uv.lock` but build it
  via different mechanisms; versions should agree but the two can drift when
  one gets stale. A team that fully moves to Bazel retires `.venv/` alongside
  `metta dev` and the duplication goes away; a team that treats Bazel as a
  permanent alternate path is accepting the double-maintenance.

- **NixOS-specific plumbing.** `NIX_LD` / `NIX_LD_LIBRARY_PATH` has to be
  forwarded explicitly in four places: the devshell `shellHook`, the root
  `.bazelrc`, `packages/mettagrid/.bazelrc`, and `nix/app_backend_pyenv.bzl`'s
  repo-rule env. Miss any one and subprocesses that resolve `/lib64/ld-linux`
  panic under nix-ld. Fine for a NixOS-only team; would need a different
  strategy if CI runs on a non-NixOS base image.

- **uv2nix is young.** Its API has shifted over the past year and could again.
  The standard-issue Bazel-Python pattern is still `rules_python` + `pip.parse`
  off a `requirements.txt`; picking uv2nix is betting that the pyproject-nix
  ecosystem stays healthy, which looks likely but isn't guaranteed.

- **Bazel repo rule runs `nix build` on every invocation.** `local = True` in
  the repo rule keeps the venv in sync with flake/uv.lock changes
  automatically. Nix itself is ~instant on cache hits, so the overhead is small
  (subprocess launch + hash check), but it's not zero. Dropping `local = True`
  would remove the overhead at the cost of `bazel` not noticing when
  `flake.nix` or `uv.lock` changes until you manually `bazel shutdown` or
  `--expunge`.

## Production

Deployed to EKS via Helm chart at `devops/charts/observatory-backend/`.

- Host: `api.observatory.softmax-research.net`
- Image built by `.github/workflows/deploy-observatory.yml`
- Database: RDS Postgres (credentials in k8s secret `observatory-backend-env`)
