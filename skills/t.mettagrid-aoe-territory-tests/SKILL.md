---
name: t.mettagrid-aoe-territory-tests
description:
  Use when adding or fixing mettagrid AOE or territory tests, including spatial-effect contracts, tick ordering,
  deterministic fixtures, and weighted territory behavior.
---

# Mettagrid AOE and Territory Tests

## Workflow

- Reproduce with the smallest mettagrid map/seed/setup and capture the exact tick or state where behavior diverges.
- Specify the contract under test before changing assertions: order, radius, inclusion/exclusion, tick timing, weights,
  and deterministic seed/map/setup.
- Trace failures to the engine/test-contract mismatch; fix engine logic before weakening tests.
- Add focused positive and negative assertions so over-broad matches or missing effects fail clearly.
- Keep C++ hot-loop changes allocation-conscious; preserve tick ordering and dependency invariants.
- Run the exact failing test first, then adjacent mettagrid AOE/territory tests before broader test runs; report
  correctness and perf impact if engine code changed.

## Integration

- **Uses:** `t.run-tests`
- **Pairs with:** `cb.implement-config-opt-jobs-auto-verbose-failures-cpp-mettagrid`, `tr.perf-eval-env`
