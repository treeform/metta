---
name: t.policy-regression
description: Use when validating behavior across a policy set, role-policy registry, or multi-policy rollout surface.
---

# Policy Regression

## Trigger

- Primary: "test all policies"
- Variant: "all policies regression"
- Variant: "all slot indices have corresponding policies"

## Workflow

- Define the policy set from the request: registry names, policy URIs, season leaderboard entries, fixed-assignment
  slots, or recipe-provided policies. Do not silently reduce the set to one representative policy.
- Exercise the contracts that differ across policies: CLI parsing, registration, bundle loading, fixed assignment,
  isolation between policies, and role-specific rollout compatibility.
- Run the focused policy coverage before broader CI:

```bash
metta pytest packages/cogames/tests/test_policy_cli_parsing.py \
  packages/cogames/tests/test_role_policy_registration.py \
  packages/cogames/tests/test_starter_role_policy_rollout_compat.py \
  tests/integration/test_policy_isolation.py \
  tests/integration/test_trained_agent_bundle.py -v
```

- Report results per policy class or URI class, not only aggregate pass/fail, so gaps in the tested policy set are
  visible.
