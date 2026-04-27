---
name: cb.cleanup-refactor
description:
  'Simplify code and remove legacy/backcompat shims while preserving behavior. Use when asked to clean up or simplify
  code.'
---

# Cleanup Refactor

## Workflow

- Identify legacy shims, redundant helpers, or dead code in the target paths.
- Prove removed paths are unused or redundant with `rg`, callsite inspection, types, or focused tests.
- Simplify or remove while keeping behavior stable and the diff minimal.
- Avoid unrelated refactors; focus on the requested cleanup.
- Run focused lint/tests for touched areas when practical.
- Summarize what was removed and why it is safe.
