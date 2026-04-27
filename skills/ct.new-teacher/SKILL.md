---
name: ct.new-teacher
description:
  Create a new CUDA teacher agent. Use when asked to add a new CUDA teacher, port a Nim agent to CUDA, or implement a
  new scripted teacher policy. Covers kernel files, Python policy class, registration, and smoke tests.
disable-model-invocation: false
---

# New CUDA Teacher

Create a CUDA scripted teacher by copying the current CUDA teacher patterns, not by inventing a new runner.

## Workflow

1. Read `metta/rl/training/cuda_teacher/README.md`.
2. Pick the closest existing teacher: `cuda_thinky_policy.py`, `cuda_planky_policy.py`, or `cuda_dinky_policy.py`.
3. Add the teacher files under `metta/rl/training/cuda_teacher/`.
4. Register the Python policy with `@register_cuda_teacher("<name>")`.
5. Add smoke/correctness tests under `tests/rl/`.
6. Run the focused CUDA teacher tests.

## Files

For `myteacher`:

```text
metta/rl/training/cuda_teacher/
  kernels/myteacher_common.cuh
  myteacher_cuda.cu
  cuda_myteacher_policy.py

tests/rl/test_cuda_myteacher_correctness.py
```

## Implementation Rules

- Prefer external pointer buffers for map/seen state when map dimensions are runtime parameters.
- Store runtime map dimensions in each agent state and pass them to helper functions.
- Use one CUDA thread per agent, early exit when `id >= N`, and reset state on `agent_done(dones, id)`.
- Launch with the existing `(N + 63) / 64` blocks and `64` threads convention.
- Parse URI query params in the Python policy for tunable dimensions or IDs.
- Compile via `torch.utils.cpp_extension.load()` with a source hash that includes `.cu` and `.cuh` files.
- Build action/tag/feature ID maps from `PolicyEnvInterface`; pass only the needed IDs into the kernel.

## Verification

Minimum checks:

- Importing the policy triggers compilation.
- `_cuda_step()` writes actions in range for a small batch.
- A short gameplay loop runs without all-zero actions or crashes.
- Existing teachers still import after registration changes.

## Integration

- **References:** `metta/rl/training/cuda_teacher/README.md`
- **Pairs with:** `t.run-tests`, `db.test-triage`
