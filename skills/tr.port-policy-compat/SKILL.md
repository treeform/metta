---
name: tr.port-policy-compat
description:
  Use when moving a policy or CUDA teacher with available source code to a new compat version, especially when
  observation features, action names, or env defaults changed and the right fix is to inspect both compat contracts and
  patch the policy rather than add runtime shims.
---

# Port Policy Across Compat

## Overview

Treat the old compat version as the policy's intended contract. Compare that contract against the target compat, find
the policy assumptions that no longer hold, patch the policy source, and verify the port on the target compat.

**Announce at start:** "I’m using tr.port-policy-compat to compare the old and new compat contracts, patch the policy
source, and verify the port on the target compat."

## Workflow

1. Pin the migration surface: source compat, target compat, policy entrypoint, target mission/recipe, and one concrete
   validation command.
2. Dump both environment contracts for the exact target env. For CvC, use:

```bash
OLD=0.25
NEW=0.26
./tools/run.py --compat-version "$OLD" recipes.experiment.export_env_interface.export output_path=/tmp/pei-old.json
./tools/run.py --compat-version "$NEW" recipes.experiment.export_env_interface.export output_path=/tmp/pei-new.json
python - <<'PY'
import json
for path in ("/tmp/pei-old.json", "/tmp/pei-new.json"):
    payload = json.load(open(path))
    print(path)
    print("actions:", payload["actions"])
    print("features:", [f["name"] for f in payload["obs_features"]])
PY
```

3. Read the policy source and mark every contract assumption: feature-name lookups, action-name lookups, hardcoded IDs,
   token parsing logic, map assumptions, and tests.
4. Patch the policy to preserve behavior on the target compat. Prefer direct source changes over wrappers. If the policy
   only exists as a checkpoint and no source is available, stop and say this skill is the wrong tool.
5. Verify narrowly first, then broadly. Run the closest policy tests or smoke-play command on the target compat. If
   possible, compare one old-compat baseline run against one new-compat port run.
6. Review the diff against `origin/main` and call out any remaining semantic gaps.

## Default Rules

- Compat version owns the observation contract. Do not add env-side dual-contract shims.
- Port code, not checkpoints. The goal is a target-compat policy source tree that is obvious and maintainable.
- Use names, not inferred IDs, when reasoning about feature changes.
- Keep the diff local to the policy and its nearest tests unless the contract dump proves the env itself is wrong.
- If the target compat removed information the old policy depended on, say that plainly and recommend retraining or a
  new implementation instead of inventing fake signals.

## Quick Reference

| Situation                                   | Default move                                                    |
| ------------------------------------------- | --------------------------------------------------------------- |
| Old policy source is in repo                | patch the parser/lookups and add focused tests                  |
| CUDA teacher keys off removed feature names | update feature mapping and smoke-test on target compat          |
| Token policy silently shifts feature IDs    | treat as contract break and port/retrain explicitly             |
| Checkpoint only, no source                  | stop and use `tr.policy-save-load-audit` or retraining workflow |

## Integration

**Uses:** `tr.policy-save-load-audit`, `t.run-tests`, `cb.review-main`  
**Pairs with:** `tr.cogames-variant-debug`, `tr.research-partner`  
**Called by:** feature-porting and compat-bump workflows that need source-level policy migration
