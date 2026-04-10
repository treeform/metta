# metta-cli-lint

Lightweight linting/formatting CLI for the metta monorepo, extracted into its own package so it can run without installing the full dependency tree (pytorch, mettagrid, etc.).

## Why a separate package?

The root `metta` package depends on the entire monorepo — cogames, mettagrid, pytorch, and more. That means `metta lint` requires a full `uv sync` before it can run. By extracting lint into a standalone workspace package with minimal dependencies (typer, rich, pydantic), we can run linting early in CI or in lightweight environments without pulling in the ML stack.

## Usage

Standalone:

```bash
uv run --package metta-cli-lint python -m metta.setup.tools.lint --fix
```

Via the main CLI (requires full install):

```bash
metta lint --fix
```

## What it inlines

To stay dependency-free from `metta-common` and `gitta`, this package inlines:

- `repo.py` — repo root discovery and `git status` parsing
- `output.py` — colored console output helpers (thin wrapper around rich)
