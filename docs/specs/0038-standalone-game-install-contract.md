# Standalone Game Install Contract

> **Status:** Implemented **Author:** Codex **Created:** 2026-04-16

## Summary

This spec defines the canonical way to hook a standalone game repo into the Metta monorepo. The game owns its code in
its own package/repo, `cogames` owns the optional dependency and runtime discovery contract, and `metta` re-exports
the same extra so `metta install <game>` works from the monorepo.

## Problem

Recent standalone-game PRs each invented a different dependency/install pattern:

- some added a `cogames` optional dependency,
- some re-exported a `metta` extra,
- some only reserved an empty extra name,
- some shelled out to a standalone CLI instead of using the `cogames` loader contract,
- some vendored the game into the workspace, which stopped being optional.

That makes follow-on game PRs harder to review and easy to implement inconsistently.

## Solution

We keep one manifest-backed contract for standalone games:

1. `packages/cogames/src/cogames/standalone_games.py` is the source of truth for runtime loading and git source
   metadata.
2. `packages/cogames/pyproject.toml` declares `game = ["package-name"]` and the matching `tool.uv.sources`
   entry.
3. `pyproject.toml` re-exports that same install path as `game = ["cogames[game]"]`.
4. `get_game()` always points missing installs at `pip install cogames[<game>]`.
5. `metta install <game>` resolves standalone game names to those re-exported extras.
6. `metta` default dependencies do not pull the standalone game in.
7. The standalone package exports any `metta play <game>` / `metta train <game>` recipe entrypoints it owns. Add a
   `recipes/game/<game>.py` bridge only when the standalone package cannot expose that surface directly yet.

## Goals

- [x] Every standalone game has one runtime-discovery entry in `cogames`.
- [x] Every standalone game uses one `cogames` extra that installs its package.
- [x] Every standalone game uses one matching `metta` extra for repo-local `metta install <game>` flows.
- [x] Default `metta` installs stay free of standalone game dependencies.
- [x] Tests fail if runtime metadata and packaging metadata drift apart.

## Non-Goals

- Supporting standalone games by default in the base `metta` environment.
- Adding backwards-compat shims for older standalone-game patterns.
- Requiring every standalone game to use the same recipe surface if a thin CLI wrapper is the only workable bridge.

## Design

### Required changes for a new standalone game

1. Add a `StandaloneGameInstall` entry in `packages/cogames/src/cogames/standalone_games.py`.
2. Set its import path, package name, and git source.
3. Add `game = ["package-name"]` to `packages/cogames/pyproject.toml` under `project.optional-dependencies`.
4. Add the matching `tool.uv.sources` entry in `packages/cogames/pyproject.toml`.
5. Add `game = ["cogames[game]"]` to the repo root `pyproject.toml` under `project.optional-dependencies`.
6. Export `play` / `train` from the standalone package if `metta play <game>` or `metta train <game>` should work.
   Add a thin `recipes/game/<game>.py` bridge only as a temporary compatibility layer.
7. Add or update focused tests that cover the recipe surface and the shared install contract.

### Rules

- The standalone repo owns the game implementation.
- `cogames` owns optional installation and runtime loading.
- `metta` re-exports the `cogames` extra; it does not add a second direct dependency or a duplicate `uv` source.
- If the standalone repo still needs dependency cleanup, fix that in the standalone repo instead of inventing a second
  install path here.
- Do not add the standalone repo to the workspace unless the goal is to vendor it permanently rather than keep it
  optional.
- If the standalone package can expose recipe entrypoints directly, prefer that over an in-tree bridge or shelling out
  to another CLI.
