---
name: t.checkpoint-smoke
description: Use when locating and smoke-testing the newest checkpoint for a run or checkpoint directory.
---

# Checkpoint Smoke

## Trigger

- Primary: "test newest checkpoint"
- Variant: "testing the newest available checkpoint"
- Variant: "run newest checkpoint"

## Workflow

- Resolve the run id or checkpoint directory, then identify the newest policy checkpoint by version/mtime. Use
  `tr.checkpoint-find` when the request is only discovery.
- Verify the checkpoint is loadable through the same URI form the downstream command will use, usually `file://...` for
  local runs or the original remote URI for published assets.
- Use the smallest meaningful smoke for the target surface:

```bash
uv run cogames play --mission cogsguard_machina_1.basic --policy "<policy-uri>" --render=none --steps=100 --autostart
```

- For training/eval requests, follow with the narrow recipe eval the user asked for. Report the exact checkpoint URI,
  version/mtime, command, and pass/fail status.
