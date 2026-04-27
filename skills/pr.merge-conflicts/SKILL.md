---
name: pr.merge-conflicts
description:
  'Resolve merge conflicts after syncing with main and explain non-trivial resolutions. Use when asked to resolve
  conflicts.'
---

# Merge Conflicts

## Workflow

- Summarize current conflict state from `git status`.
- Inspect stack/branch topology, including dependent branches, before choosing merge, rebase, or restack.
- Inspect conflict markers and classify conflicted files as feature logic, generated output, or infrastructure/config
  churn.
- Resolve by preserving branch intent for owned feature logic while preferring current mainline behavior for unrelated
  churn.
- Remove repeated conflict artifacts such as duplicated imports, registrations, tests, docs, or stale scaffolding.
- Call out any non-trivial choices, follow-up restack steps, and why they were made.
- Stage resolved files and report remaining conflicts (if any).
- Run targeted tests/lint for conflict-heavy touched areas when practical, or provide the exact verification commands.
