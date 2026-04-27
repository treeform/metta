---
name: db.test-triage
description:
  'Diagnose pytest or CI failures, identify root cause, and implement the minimal fix. Use when tests fail or CI reports
  errors.'
---

# Test Triage

## Workflow

- Run the requested test command (or `metta pytest --changed` if none is provided) to reproduce the failure in a focused
  way.
- Read failure output and identify the first actionable frame.
- Inspect relevant code paths and determine root cause.
- Implement the smallest sensible fix; avoid unrelated refactors.
- Re-run the original failing target after the fix; broaden only when the touched surface warrants it.
- Report pass/fail status plus any follow-up risks.
