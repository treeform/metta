# CUDA Teacher

CUDA teachers are scripted agent policies that run **in the trainer process on GPU**, providing
action recommendations to the student during rollout. They replace the env-side supervisor path
and run batched across all agents in a single kernel launch.

## Architecture

```
train.py
  └── CudaTeacherRunner          (__init__.py)
        └── MultiAgentPolicy     (cuda_*_policy.py)
              └── _cuda_step()
                    └── ext.teacher_step(obs, actions, states, dones, ...)
                          └── __global__ kernel  (one thread per agent)
```

### Registry

Every teacher self-registers via `@register_cuda_teacher("name")` on its policy class.
`CudaTeacherRunner` auto-discovers all sibling modules on first use, then looks up the
short name from the URI (`metta://policy/cinky` → `"cinky"`).

URI query params are parsed by the policy's `__init__` and can override defaults:
`metta://policy/cinky?map_w=98&map_h=98`

### Compilation

Extensions are compiled JIT by `torch.utils.cpp_extension.load()` on first use and cached.
The cache key includes a hash of all `.cu` and `.cuh` files — any change to a header
forces recompilation. This is handled by `_sources_hash()` in each policy module.

## Agent State Pattern

Each agent has a persistent state struct allocated in GPU global memory.

**Thinky** — inline map arrays (compile-time size):
```c
struct AgentState {
    CellCompact map[MAP_H][MAP_W];   // inline — size baked in at compile time
    uint32_t    seen[MAP_H * MAP_W / 32];
    int16_t     pos_x, pos_y;
    // ...
};
```

**Planky / Dinky** — external pointer buffers (runtime size):
```c
struct PlankyAgentState {
    int map_w, map_h;          // runtime dimensions
    CellCompact* map;          // pointer into global_map tensor
    uint32_t*   seen;          // pointer into global_seen tensor
    int16_t     pos_x, pos_y;
    // ...
};
```
External buffers are allocated once in Python as contiguous tensors and sliced per-agent
in the `init_states` kernel. This avoids recompilation when map size changes.

## Kernel Conventions

- **One thread per agent**: `int agent_id = blockIdx.x * blockDim.x + threadIdx.x;`
- **Early exit**: `if (agent_id >= N) return;`
- **Episode reset**: check `agent_done(dones, agent_id)` and reinitialise state
- **Launch config**: `(N + 63) / 64` blocks × 64 threads
- **Observation layout**: `[N, T, 3]` uint8 — T tokens, each (feature_id, value, token_type)
- **Actions**: `int64_t[N]` written in-place
- **Stopwatch**: teacher time is attributed to `_rollout.td_prep.teacher`

## Shared Utilities (`kernels/shared.cuh`)

| Utility | Description |
|---------|-------------|
| `CellCompact` | Per-cell map data: tag (int8), flags (uint8) |
| `in_map(mx, my, w, h)` | Bounds check |
| `to_mx/to_my/to_wx/to_wy` | World ↔ map coords (map origin = centre) |
| `within_obs_shape(dr, dc, rr, cr)` | Circular observation mask |
| `is_seen_bit / set_seen_bit` | Seen bitfield ops |
| `manhattan(x1,y1,x2,y2)` | Manhattan distance |
| `NimRng` + `nim_rand` | xoroshiro128+ RNG matching Nim stdlib exactly |
| `DX[4] / DY[4]` | Cardinal directions: E, W, N, S |

## Existing Teachers

| Teacher | URI | Map | Notes |
|---------|-----|-----|-------|
| **thinky** | `metta://policy/thinky` | 128×128 compile-time | Largest, A* pathfinding, exploration |
| **planky** | `metta://policy/planky` | runtime (default 128) | Medium, full planky logic, flat SPS across map sizes |
| **cinky** | `metta://policy/cinky?map_w=98&map_h=98` | runtime (defaults to machina_1 playable size, currently 98) | Smallest/fastest, O(map area) sweeps |

## Adding a New Teacher

### 1. Kernel files

Create `kernels/myteacher_common.cuh` for agent state and helpers:
```c
#pragma once
#include "shared.cuh"

struct MyTeacherAgentState {
    int map_w, map_h;
    CellCompact* map;
    uint32_t* seen;
    int16_t pos_x, pos_y;
    // ... your state fields
};
```

Create `myteacher_cuda.cu` with:
- `init_states_kernel` — allocates per-agent pointers into global buffers, zeros state
- `teacher_step_kernel` — main per-agent logic
- `PYBIND11_MODULE` exporting `init_states` and `teacher_step`

### 2. Python policy class

Create `cuda_myteacher_policy.py`:
```python
from metta.rl.training.cuda_teacher import register_cuda_teacher
from mettagrid.policy.policy import MultiAgentPolicy

@register_cuda_teacher("myteacher")
class CudaMyTeacherPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info, device="cuda", policy_uri="", **kwargs):
        # parse URI query params if needed
        super().__init__(policy_env_info, device=device)
        self._ext = load(name=f"myteacher_cuda_{_sources_hash()}", ...)
        # build ID maps from policy_env_info
        # allocate state tensors

    def _cuda_step(self, observations, actions, dones=None):
        if self._states is None:
            self._init(observations.shape[0])
        self._ext.teacher_step(observations, actions, self._states, dones, ...)
```

### 3. Tests

Add smoke tests in `tests/rl/test_cuda_myteacher_correctness.py` using the
harness in `tests/rl/cuda_teacher_harness.py`:
- compile check
- actions are sane (valid range, not all-zero)
- gameplay runs for N steps without crash

### 4. Register URI

The teacher auto-registers when the module is imported. The URI `metta://policy/myteacher`
maps to the `"myteacher"` key passed to `@register_cuda_teacher`.

## Performance Notes

- **Bottleneck is global memory bandwidth**, not compute. GPU util ~12% with teachers —
  the GPU is not saturated. Each agent's state struct is read cold from global memory every step.
- **Cinky** sweeps O(map_area) cells per step — cost scales with map size. Use 88×88 for
  tournament maps (machina_1).
- **Planky** A* visits only cells along the path — flat SPS across all map sizes.
- **Thinky** has inline map arrays — changing map size requires recompilation. Use planky/cinky
  pattern for runtime flexibility.
- Fitness threshold: >80% of baseline SPS. Below this the teacher costs more than it can gain.
