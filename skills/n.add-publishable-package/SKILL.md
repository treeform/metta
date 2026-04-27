---
name: n.add-publishable-package
description:
  Add a new publishable Python package to the monorepo. Guides through pyproject.toml setup, GitHub Actions workflow,
  PyPI trusted publisher, child repo, and publish.py integration. Use when creating a package that needs to be published
  to PyPI.
---

# Add Publishable Package

Add a package to the existing PyPI publish system. Keep UI-only steps explicit for the user to perform.

Read `metta/setup/tools/PUBLISHING.md` first; it is the source of truth for orchestration, wait gates, dependency
pinning, and episode-runner image behavior.

## Prerequisite

The package already exists under `packages/{package}/` with code and a basic `pyproject.toml`.

## Workflow

1. Update `packages/{package}/pyproject.toml` to use `setuptools_scm==8.1.0`, `dynamic = ["version"]`, and a
   `[tool.setuptools_scm]` tag regex matching `{package}-v*`. Copy the current pattern from `packages/cogames/` or
   `packages/softmax-cli/`.
2. Add `.github/workflows/release-{package}.yml`. Start from `release-cogames.yml` for pure Python or
   `release-mettagrid.yml` for compiled wheels.
3. Ask the user to create GitHub environments `{package}-pypi` and `{package}-testpypi`.
4. Ask the user to configure PyPI and TestPyPI trusted publishers for repo `Metta-AI/metta`, workflow
   `release-{package}.yml`, and the matching environment names.
5. Register the package in `metta/setup/tools/publish.py`: `Package`, `_RELEASE_WORKFLOW_URL_FOR_PACKAGE`, and
   dependency orchestration if needed.
6. If a standalone child repo is needed, ask the user to create `github.com/Metta-AI/{package}` and wire
   `devops/git/push_child_repo.py`.
7. Verify with dry runs and TestPyPI dispatch.

## Commands

```bash
uvx --from build pyproject-build packages/{package}
metta publish {package} --dry-run
metta publish {package} --dry-run --force
gh workflow run release-{package}.yml -f publish=yes -f target=testpypi
```

## Checklist

- `pyproject.toml` builds a versioned wheel from tags.
- Release workflow has tag trigger `{package}-v*`, OIDC permissions, and the correct PyPI environments.
- GitHub environments and PyPI trusted publishers exist.
- `publish.py` can dispatch the workflow through `metta publish {package}`.
- Dependency publishing and child repo sync are wired only when the package actually needs them.

## Integration

- **References:** `metta/setup/tools/PUBLISHING.md`, `metta/setup/tools/publish.py`
- **Pairs with:** `sk.make-skill`, `n.monitor-infra`
