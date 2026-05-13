---
name: t.scripted-agent-tests
description:
  Use when adding or updating tests for scripted agent behavior across CoGames roles, scenario fixtures, or policy
  variants.
---

# Scripted Agent Tests

## Trigger

- Primary: "comprehensive scripted agent behavior tests"
- Variant: "cogames agent unit tests"
- Variant: "scripted policy scenario tests"

## Workflow

- Locate the owned behavior first: `../agent-policies/src/agent_policies/policies/scripted/`,
  `packages/cogames/src/cogames/policy/`, `packages/mettagrid/python/src/mettagrid/envs/mettagrid_puffer_env.py`, or
  CUDA teacher code if the policy runs in trainer-side kernels.
- Prefer deterministic scenario/unit tests over broad tournament evals. Pin role assignment, seed, map/scenario, and
  step count so failures identify one behavior.
- Lock the relevant contract explicitly: policy URI parsing, role counts, gear acquisition, resource deposit, junction
  control, action-index encoding, or observation parsing.
- Validate with the nearest touched test plus the smallest relevant policy smoke, for example:

```bash
metta pytest packages/cogames/tests/test_role_policy_registration.py \
  packages/cogames/tests/test_starter_role_policy_rollout_compat.py \
  packages/mettagrid/tests/test_mettagrid_puffer_env.py -v
```
