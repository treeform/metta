---
name: db.fix-traceback
description:
  'Analyze a traceback or error log, identify root cause, and implement the minimal fix with a short summary. Use when a
  traceback is provided.'
---

# Fix Traceback

## Workflow

- Reproduce the traceback with the provided command when one is available.
- Locate the first actionable frame in the traceback or log.
- Identify the root cause and implement the smallest fix.
- Summarize why it broke and why the fix works.
- Verify with the focused command or provide the exact command if it cannot be run.
