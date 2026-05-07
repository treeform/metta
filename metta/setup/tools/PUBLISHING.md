# Publishing Packages

This document describes how `metta publish` works for the publishable packages: mettagrid, cogames, and softmax-cli.

## Version Scheme

Both packages use a `{compat}.{patch}` version format (e.g., `0.4.2`). The compat portion is a shared compatibility
string stored in the `COMPAT_VERSION` file at repo root (e.g., `0.4`). The patch is auto-incremented per package.

- `compat` -- bumped manually for breaking changes (e.g., `0.4` → `0.5`)
- `patch` -- auto-bumped by `metta publish` from the latest `{package}-v{compat}.*` tag

Tag format: `{package}-v{compat}.{patch}` (e.g., `cogames-v0.4.2`).

## Dependency Chain

```
cogames → mettagrid
cogames → softmax-cli
```

Each package pins its dependencies to exact versions (`==X.Y.Z`) at publish time. When publishing cogames, mettagrid is
pinned to its latest patch for the current compat version (resolved independently from mettagrid's own tags), and
`softmax-cli` is pinned to the exact version selected for that release.

`softmax-cli` has no internal dependencies and is published independently.

## Quick Reference

```bash
metta publish cogames                 # Full flow: mettagrid → softmax-cli → cogames
metta publish softmax                 # Just softmax-cli
metta publish mettagrid               # Just mettagrid
metta publish cogames --dry-run --force  # Preview without doing anything
```

## Full Flow: `metta publish cogames`

### Prerequisites

- On `main` with a clean working tree (or pass `--force` to bypass)
- Git remote pointing to `Metta-AI/metta`

### 1. Setup

Fetches tags from origin, reads `COMPAT_VERSION`, finds the latest `cogames-v{compat}.*` tag, and bumps the patch (e.g.,
`0.4.1` → `0.4.2`). Prints a release summary.

### 2. Orchestration prompt

```
Also publish mettagrid first (and update cogames' mettagrid pin)? [Y/n]:
```

If **no**: skips dependency publishing, publishes cogames with mettagrid pinned to mettagrid's latest patch for the current compat
version.

### 3. Plan dependency releases and pin cogames

When you answer yes to publishing mettagrid and/or softmax-cli first, `metta publish` computes the planned dependency
versions before pushing any tags. It then writes those exact pins to `packages/cogames/pyproject.toml`, creates a
Graphite branch for the pin update, and publishes dependency tags from that consistent commit.

This avoids tagging softmax-cli or mettagrid from a commit where cogames still points at the previous dependency
version.

### 4. Publish mettagrid

Recursively calls `_publish(Package.METTAGRID)`:

- Bumps the mettagrid version tag (e.g., `0.4.1` → `0.4.2`)
- Creates and pushes git tag `mettagrid-v0.4.2` to origin
- Posts release announcement to Discord
- Pushes filtered git history to the `Metta-AI/mettagrid` child repo

The tag push triggers `.github/workflows/release-mettagrid.yml`, which builds multi-platform wheels (Linux x86, Linux
ARM, macOS) and publishes to PyPI via OIDC trusted publisher.

### 5. Publish softmax-cli

Recursively calls `_publish(Package.SOFTMAX)`:

- Bumps the softmax-cli version tag (e.g., `0.4.1` → `0.4.2`)
- Creates and pushes git tag `softmax-v0.4.2` to origin
- Posts release announcement to Discord
- Pushes filtered git history to the `Metta-AI/softmax-cli` child repo

The tag push triggers `.github/workflows/release-softmax.yml`, which builds the wheel from `packages/softmax-cli`,
runs smoke tests, and publishes to PyPI via OIDC trusted publisher.

### 6. Publish cogames

Continues the original `_publish(Package.COGAMES, ...)` call:

- Submits the pin branch with Graphite auto-merge after dependency tag pushes succeed
- Creates git tag `cogames-v0.4.2` on the pin branch, pushes filtered history and tags to `Metta-AI/cogames`, then
  pushes the parent repo tag so the release workflow cannot check out the child repo before the child tag exists
- Posts to Discord

The tag push triggers `.github/workflows/release-cogames.yml`, which builds the wheel, waits for the pinned mettagrid
and softmax-cli versions to appear on PyPI (polls every 60s, 25-min timeout), installs `.[test,cogsguard]`, and runs
the smoke tests before publishing.

## CI Workflows

Each package has a release workflow at `.github/workflows/release-{package}.yml` triggered by tag pushes matching
`{package}-v*`.

| Package     | Build          | Wait gates                 | Tests                    | Publish       |
| ----------- | -------------- | -------------------------- | ------------------------ | ------------- |
| mettagrid   | Multi-platform | None                       | None                     | PyPI via OIDC |
| cogames     | Pure Python    | mettagrid + softmax-cli on PyPI (40 min) | pytest + CLI smoke tests | PyPI via OIDC |
| softmax-cli | Pure Python    | None                       | pytest + CLI smoke tests | PyPI via OIDC |

All workflows use PyPI trusted publishers (OIDC) -- no API tokens needed. Each requires two GitHub environments:
`{package}-pypi` and `{package}-testpypi`.

Workflows also support manual dispatch (`workflow_dispatch`) with options to target testpypi for safe testing.

## Discord Notifications

Two Discord messages are sent per package:

1. **"releasing..."** -- sent by `publish.py` when the tag is pushed (before CI runs). Uses the webhook URL from AWS
   Secrets Manager (`discord/channel-webhook/updates`).
2. **"published to PyPI"** -- sent by the CI workflow after successful publish. Uses the `DISCORD_WEBHOOK_URL` GitHub
   Actions secret (must be configured in the repo).

## What You End Up With

After a full `metta publish cogames`:

- 3 new git tags pushed to origin
- 3 CI workflows triggered (running in parallel, with wait gates ensuring correct ordering)
- 1 PR to merge the mettagrid pin back to main (if you opted into pinning)
- Packages appear on PyPI in order: mettagrid first, softmax-cli second, then cogames (cogames waits for both)

### `metta publish mettagrid`

Publishes mettagrid only. No orchestration, no dependency pinning.

## Episode Runner Images

After cogames is published, `.github/workflows/build-episode-runner-image.yml` builds and pushes the episode runner
Docker image with three tags:

- `episode-runner:cogames-{version}` -- immutable, for auditability (e.g., `cogames-0.4.2`)
- `episode-runner:compat-v{compat}` -- mutable, retagged on each patch (e.g., `compat-v0.4`)
- `episode-runner:latest` -- mutable, always points to the newest build

When only the image definition changes on `main`, the workflow rebuilds with the latest published cogames version but
only pushes `episode-runner:main-{sha}` and `episode-runner:latest`. It does not retag `cogames-{version}` or
`compat-v{compat}` because those tags represent package releases.

Tournament seasons record their `compat_version` and dispatch jobs using the `compat-v{compat}` image tag. This allows
concurrent seasons on different compat versions. Seasons with no compat version fall back to `EPISODE_RUNNER_IMAGE` env
var (typically `latest`).

## Breaking Changes

To introduce a breaking change:

1. Bump `COMPAT_VERSION` (e.g., `0.4` → `0.5`)
2. Publish both packages -- they'll get `0.5.0` versions
3. New seasons created after the publish will record `compat_version=0.5`
4. Old seasons continue running on `compat-v0.4` images

## Key Files

| File                                               | Purpose                                      |
| -------------------------------------------------- | -------------------------------------------- |
| `COMPAT_VERSION`                                   | Shared compat version string (e.g., `0.4`)   |
| `common/src/metta/common/compat_version.py`        | Shared version parsing helpers               |
| `metta/setup/tools/publish.py`                     | CLI tool: versioning, tagging, orchestration |
| `.github/workflows/release-mettagrid.yml`          | CI: multi-platform build + PyPI publish      |
| `.github/workflows/release-cogames.yml`            | CI: build, wait for mettagrid, test, publish |
| `.github/workflows/release-softmax.yml`            | CI: build, test, publish softmax-cli         |
| `.github/workflows/build-episode-runner-image.yml` | CI: build + push episode runner Docker image |
| `devops/git/push_child_repo.py`                    | Syncs filtered git history to child repos    |
| `packages/{package}/pyproject.toml`                | Package metadata, setuptools_scm config      |
