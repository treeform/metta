# PR-to-Merged Process

This documents how a pull request currently gets from "open" to "merged" in the metta monorepo (`Metta-AI/metta`). It
describes the system as-is (derived from workflow files, branch protection config, and repo conventions), not an
aspirational design or a proposal for changes.

## Overview

Merging requires two things: **a passing `Tests` status check** and **at least one approving review**. Both can be
overridden. The repo uses Graphite for stack-based PR management and its merge queue for final integration.

## Required Status Checks

A single aggregated check called **`Tests`** gates merge. It is the `tests-summary` job in `checks.yml`, which
succeeds only if all upstream jobs pass (or are skipped due to irrelevance). The upstream jobs are:

| Job | Scope | Timeout |
| --- | --- | --- |
| Lint | ruff, import-linter | — |
| Type Check | pyright/mypy | — |
| Python Tests | pytest with 4 workers | 30 min |
| JavaScript Tests | turbo test | 10 min |
| C++ Tests | mettagrid C++ (only if `packages/mettagrid/` changed) | 10 min |
| Nim Tests | mettagrid Nim (only if `packages/mettagrid/` changed) | 10 min |
| Bazel Tests | app_backend, cogames, gitta, softmax-cli, pufferlib-core, mettagrid | 30 min |
| Recipe Tests | smoke tests for production recipes | 10 min |
| Episode Runner Compat | cross-version compatibility (only if cogames/mettagrid changed) | 15 min |
| CoGames Docsync | documentation sync check (currently disabled, manual-only) | — |

### Intelligent skipping

Not all jobs run on every PR:

- **File-change filtering** (`dorny/paths-filter`): jobs run only when relevant files change. For example, C++/Nim
  tests only run when `packages/mettagrid/` is modified.
- **Graphite CI Optimizer** (`withgraphite/graphite-ci-action`): Graphite can signal to skip the entire workflow when it
  determines the commit has already been tested (e.g., mid-stack PRs that haven't changed since their last run).
- **No source changes**: if no source code files changed at all, all test jobs are skipped (the `Tests` summary still
  passes).

### Force-running checks

Manual workflow dispatch (`workflow_dispatch`) accepts `force_*` boolean inputs to run individual test suites regardless
of file-change detection. Useful when debugging CI or validating infrastructure changes.

## Code Review Requirement

Branch protection requires **at least one approving review** before merge. There are several ways this is satisfied:

### Standard review

A teammate reviews and approves the PR through the GitHub or Graphite UI.

### Self-approval ("blessed")

The PR author adds the `blessed` label to their own PR. The `bless.yml` workflow:

1. Verifies the labeler is the PR author (not a bot, not someone else).
2. If valid, auto-approves the PR.
3. Sends a notification to a Discord channel for visibility.

This is the "force merge" escape hatch — it bypasses human review while maintaining an audit trail.

**Restrictions:** The `blessless.yml` workflow prevents blessed PRs from touching files listed in `.blessless` (read
from the *base branch* to prevent in-PR bypass). Currently protected:

- `.github/workflows/bless.yml`
- `.github/workflows/blessless.yml`
- `.blessless` itself

If a blessed PR touches these files, the check fails and the author must get standard review or split the changes.

### Auto-approve workflows

Several workflows auto-approve PRs that *exclusively* touch low-risk paths:

| Workflow | Allowed paths |
| --- | --- |
| `auto-approve-ai-docs.yml` | `docs/ai/**/*.md`, `docs/skills.md`, `skills/**` |
| `auto-approve-bardo.yml` | bardo app paths |
| `auto-approve-chatprop.yml` | chatprop paths |
| `auto-approve-cogames-agents.yml` | cogames agent docs |
| `auto-approve-cogames-mettagrid-version-bumps.yml` | version bump files |
| `auto-approve-dashboard.yml` | dashboard paths |
| `auto-approve-trainingboard.yml` | trainingboard paths |
| `cogamer-auto-approve.yml` | `packages/cogamer/**` |
| `cogamer-api-auto-approve.yml` | `packages/cogamer-api/**` |

If any file in the PR falls outside the allowed set, auto-approve does not fire and standard review is needed.

## Agent Review

The `agent-review.yml` workflow runs Claude Code on every non-draft PR. It is **informational only** — it posts
comments but does not approve or block merge.

Review scope is determined by `.agentowners/` directories. Each contains a `REVIEW.md` with domain-specific review
instructions. The agent reviews only the diff scoped to that directory's parent. Currently:

- `.github/workflows/.agentowners/REVIEW.md` — CI/CD workflow security and correctness.

Additional `.agentowners/` directories can be added anywhere in the tree to expand coverage.

## Merge Queue (Graphite)

The repo uses **Graphite's merge queue**, not GitHub's native merge queue.

### How it works

1. PRs are submitted via `gt submit` (pushes branch, creates/updates PR on GitHub and Graphite).
2. When checks pass and review is approved, the PR enters Graphite's merge queue.
3. Graphite rebases, re-runs checks if needed, and squash-merges to `main`.
4. Graphite may delete the head branch before GitHub fires the `closed` event — cleanup workflows use
   `pull_request_target` to handle this race.

### Implications

- **All merges are squash merges.** Individual commits on a branch are collapsed into one commit on `main`.
- **Stack ordering is managed by Graphite.** In a stack, dependent PRs merge in order — if PR 2 depends on PR 1,
  PR 1 merges first.
- **Merge conflicts are rebased away.** Graphite rebases onto the latest `main` before merging.

## Renovate (Dependency Updates)

Renovate manages dependency PRs with auto-merge for low-risk updates:

- Patch updates on stable packages (rich, click, pyyaml, etc.) auto-merge if CI passes.
- Major version updates require explicit approval via the dependency dashboard.
- PRs are labeled `dependencies` + `automated`.

## Other Repositories

### Child repos (monorepo mirrors)

`Metta-AI/mettagrid`, `Metta-AI/cogames`, `Metta-AI/cogamer`, `Metta-AI/pufferlib-core`, `Metta-AI/softmax-cli` are
**one-way mirrors** of monorepo subdirectories:

- Changes go through the monorepo's PR process.
- On merge to `main`, sync workflows push the relevant subdirectory to the child repo.
- Child repos have their own branch protection configured separately (not defined in this codebase).
- Direct PRs to child repos are discouraged — changes should flow through the monorepo.

### Independent repos

Other repos in the `Metta-AI` org have their own PR processes:

- **`Metta-AI/bitworld`** — standalone game environment (Nim). Has its own CI and review setup.
- **`Metta-AI/softmax-plugins`** — shared Graphite workflow skills consumed by Claude Code and Codex across repos.

These repos are not managed by the monorepo's workflows. Their branch protection, required checks, and review
requirements are configured independently. Details of their specific merge processes are not documented here yet.

## Summary of Override Mechanisms

| Mechanism | What it overrides | Audit trail |
| --- | --- | --- |
| `blessed` label | Review requirement | Discord notification, PR label, approval comment |
| Graphite CI skip | Test execution | Graphite dashboard shows skip reason |
| `workflow_dispatch` force flags | File-change skip logic | Workflow run visible in Actions tab |
| Auto-approve workflows | Review requirement (scoped) | Approval posted by GitHub Actions bot |
