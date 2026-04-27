---
name: r.make-package
description:
  Use when creating a new Python package in packages/ that needs uv workspace registration, src layout, and standalone
  PyPI/git repo readiness
---

# Make Package

Scaffold a new `packages/<name>/` Python package and register it in the uv workspace.

**Announce at start:** "Creating new package `<name>` in packages/."

## Workflow

1. Determine package name, import name, description, dependencies, Python version, and whether the root project should
   depend on it.
2. Create `packages/<name>/` with `src/<import_name>/`, `tests/`, `README.md`, `LICENSE`, `.gitignore`, and
   `pyproject.toml`.
3. Add `src/<import_name>/__init__.py` and empty `src/<import_name>/py.typed`.
4. Register `packages/<name>` under root `[tool.uv.workspace].members`.
5. Add `[tool.uv.sources] <pypi-name> = { workspace = true }`.
6. Add root `[project].dependencies` only if the user wants the root package to depend on it.
7. Verify with `uv sync` and an import smoke.

## Commands

```bash
REPO_ROOT=$(git rev-parse --show-toplevel)
PKG_DIR="$REPO_ROOT/packages/<name>"
IMPORT_NAME="<import_name>"
mkdir -p "$PKG_DIR/src/$IMPORT_NAME" "$PKG_DIR/tests"
touch "$PKG_DIR/src/$IMPORT_NAME/py.typed" "$PKG_DIR/tests/__init__.py"
```

Use existing package `pyproject.toml` files as templates. For publishable packages, use `n.add-publishable-package`
instead of static version scaffolding.

```bash
cd "$REPO_ROOT"
uv sync
uv run python -c "import <import_name>; print('OK')"
```

## Required Package Files

| File                            | Purpose                              |
| ------------------------------- | ------------------------------------ |
| `pyproject.toml`                | package metadata, deps, build config |
| `src/<import_name>/__init__.py` | package entry point                  |
| `src/<import_name>/py.typed`    | PEP 561 marker                       |
| `.gitignore`                    | build/cache exclusions               |
| `README.md`                     | standalone docs                      |
| `LICENSE`                       | package license                      |
| `tests/`                        | package tests                        |

## Integration

**Pairs with:** `n.add-publishable-package`, `sk.make-skill`
