---
name: ct.new-teacher
description:
  Create a new CUDA teacher agent. Use when asked to add a new CUDA teacher, port a Nim agent
  to CUDA, or implement a new scripted teacher policy. Covers kernel files, Python policy class,
  registration, and smoke tests.
disable-model-invocation: false
---

# New CUDA Teacher

Creates a complete CUDA teacher implementation. Read
`metta/rl/training/cuda_teacher/README.md` for architecture background before starting.

## Files to create

For a teacher named `myteacher`:

```
metta/rl/training/cuda_teacher/
  kernels/
    myteacher_common.cuh     ← agent state struct + teacher-specific helpers
  myteacher_cuda.cu          ← CUDA kernel + pybind11 module
  cuda_myteacher_policy.py   ← Python policy class + @register_cuda_teacher

tests/rl/
  test_cuda_myteacher_correctness.py   ← smoke tests
```

## Step 1: Agent state (`kernels/myteacher_common.cuh`)

Use **external pointer buffers** (not inline arrays) for map/seen so map size is a runtime parameter:

```c
#pragma once
#include "shared.cuh"

struct MyTeacherAgentState {
    // Runtime map dimensions
    int map_w, map_h;
    CellCompact* map;          // [map_h * map_w] — pointer into global_map tensor
    uint32_t*    seen;         // [(map_h * map_w + 31) / 32] — pointer into global_seen tensor

    // Position (world coords)
    int16_t pos_x, pos_y;

    // Episode tracking
    uint8_t first_step;

    // ... your state fields
};

// Convenience wrappers (always pass runtime dims from state)
__device__ __forceinline__ bool myteacher_in_map(int mx, int my, const MyTeacherAgentState* s) {
    return in_map(mx, my, s->map_w, s->map_h);
}
__device__ __forceinline__ CellCompact* myteacher_cell(MyTeacherAgentState* s, int mx, int my) {
    return &s->map[my * s->map_w + mx];
}
```

## Step 2: CUDA kernel (`myteacher_cuda.cu`)

```c
#include <torch/extension.h>
#include <cuda_runtime.h>
#include "kernels/myteacher_common.cuh"

// ── init_states kernel ────────────────────────────────────────────────────
__global__ void init_states_kernel(
    MyTeacherAgentState* states,
    int N, int map_w, int map_h,
    CellCompact* global_map,
    uint32_t* global_seen,
    /* your ID params */
) {
    int id = blockIdx.x * blockDim.x + threadIdx.x;
    if (id >= N) return;
    MyTeacherAgentState* s = &states[id];
    s->map_w = map_w;
    s->map_h = map_h;
    s->map  = &global_map[id * map_h * map_w];
    s->seen = &global_seen[id * ((map_h * map_w + 31) / 32)];
    s->first_step = 1;
    // zero map
    for (int i = 0; i < map_h * map_w; i++) { s->map[i].tag = -1; s->map[i].flags = 0; }
    for (int i = 0; i < (map_h * map_w + 31) / 32; i++) s->seen[i] = 0;
}

// ── teacher_step kernel ───────────────────────────────────────────────────
__global__ void teacher_step_kernel(
    const uint8_t* __restrict__ obs,   // [N, T, 3]
    int64_t* __restrict__ actions,     // [N]
    MyTeacherAgentState* __restrict__ states,
    const bool* __restrict__ dones,
    int N, int T, int map_w, int map_h
) {
    int id = blockIdx.x * blockDim.x + threadIdx.x;
    if (id >= N) return;
    MyTeacherAgentState* s = &states[id];

    if (agent_done(dones, id)) {
        s->first_step = 1;
        // reset state fields
        for (int i = 0; i < map_h * map_w; i++) { s->map[i].tag = -1; s->map[i].flags = 0; }
        for (int i = 0; i < (map_h * map_w + 31) / 32; i++) s->seen[i] = 0;
    }

    // Parse observation, update map, decide action
    // ... your logic here ...

    actions[id] = 0; // placeholder
}

// ── Python bindings ───────────────────────────────────────────────────────
void init_states(int N, torch::Tensor states_t, int map_w, int map_h,
                 torch::Tensor global_map, torch::Tensor global_seen,
                 /* your ID args */) {
    auto* states = reinterpret_cast<MyTeacherAgentState*>(states_t.data_ptr<uint8_t>());
    int blocks = (N + 63) / 64;
    init_states_kernel<<<blocks, 64>>>(states, N, map_w, map_h,
        reinterpret_cast<CellCompact*>(global_map.data_ptr<uint8_t>()),
        reinterpret_cast<uint32_t*>(global_seen.data_ptr<uint32_t>())
        /* your ID args */);
}

void teacher_step(torch::Tensor obs, torch::Tensor actions, torch::Tensor states_t,
                  torch::optional<torch::Tensor> dones_t, int N, int T, int map_w, int map_h) {
    auto* states = reinterpret_cast<MyTeacherAgentState*>(states_t.data_ptr<uint8_t>());
    const bool* dones = dones_t.has_value() ? dones_t->data_ptr<bool>() : nullptr;
    int blocks = (N + 63) / 64;
    teacher_step_kernel<<<blocks, 64>>>(obs.data_ptr<uint8_t>(), actions.data_ptr<int64_t>(),
        states, dones, N, T, map_w, map_h);
}

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) {
    m.def("init_states",  &init_states);
    m.def("teacher_step", &teacher_step);
}
```

## Step 3: Python policy class (`cuda_myteacher_policy.py`)

```python
from __future__ import annotations
import hashlib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import torch
from torch.utils.cpp_extension import load

from metta.rl.training.cuda_teacher import register_cuda_teacher
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

CUDA_DIR = Path(__file__).parent

def _sources_hash() -> str:
    h = hashlib.md5()
    for pattern in ("*.cu", "kernels/*.cuh"):
        for f in sorted(CUDA_DIR.glob(pattern)):
            h.update(f.read_bytes())
    return h.hexdigest()[:8]

@register_cuda_teacher("myteacher")
class CudaMyTeacherPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cuda",
                 map_w: int = 88, map_h: int = 88, policy_uri: str = "", **kwargs):
        # Parse URI query params: metta://policy/myteacher?map_w=88&map_h=88
        if policy_uri:
            qs = parse_qs(urlparse(policy_uri).query)
            if "map_w" in qs: map_w = int(qs["map_w"][0])
            if "map_h" in qs: map_h = int(qs["map_h"][0])

        super().__init__(policy_env_info, device=device)
        self.device = torch.device(device if torch.cuda.is_available() else "cpu")
        self._map_w = map_w
        self._map_h = map_h

        self._ext = load(
            name=f"myteacher_cuda_{_sources_hash()}",
            sources=[str(CUDA_DIR / "myteacher_cuda.cu")],
            extra_include_paths=[str(CUDA_DIR)],
            extra_cuda_cflags=["-O3", "--use_fast_math"],
            verbose=False,
        )

        # Build ID maps from PolicyEnvInterface
        feat = {f.name: f.id for f in policy_env_info.obs_features}
        act  = {name: idx for idx, name in enumerate(policy_env_info.all_action_names)}
        tag  = {name: idx for idx, name in enumerate(policy_env_info.tags)}

        # Store IDs needed by kernel as int tensors on device
        # self._feat_ids = torch.tensor([...], dtype=torch.int32, device=self.device)

        self._states = None
        self._map = None
        self._seen = None

    def _init(self, N: int) -> None:
        map_w, map_h = self._map_w, self._map_h
        seen_stride = (map_h * map_w + 31) // 32
        import ctypes
        state_size = ctypes.sizeof(...)  # sizeof(MyTeacherAgentState)
        self._states = torch.zeros(N * state_size, dtype=torch.uint8, device=self.device)
        self._map    = torch.zeros(N * map_h * map_w * 2, dtype=torch.uint8, device=self.device)
        self._seen   = torch.zeros(N * seen_stride, dtype=torch.uint32, device=self.device)
        self._ext.init_states(N, self._states, map_w, map_h, self._map, self._seen)

    def _cuda_step(self, observations: torch.Tensor, actions: torch.Tensor,
                   dones: torch.Tensor | None = None) -> None:
        N = observations.shape[0]
        if self._states is None:
            self._init(N)
        T = observations.shape[1]
        self._ext.teacher_step(observations, actions, self._states, dones, N, T,
                                self._map_w, self._map_h)
```

## Step 4: Smoke tests

Use the harness in `tests/rl/cuda_teacher_harness.py`. Minimum tests:

```python
def test_myteacher_compiles(teacher_fixture):
    pass  # fixture import triggers compilation

def test_myteacher_actions_sane(teacher_fixture):
    obs, actions, dones = make_batch(N=8)
    teacher_fixture._cuda_step(obs, actions)
    assert actions.min() >= 0
    assert actions.max() < num_actions
    assert not (actions == 0).all()

def test_myteacher_gameplay(teacher_fixture):
    # run N steps, check no crash, actions stay in range
    for _ in range(200):
        teacher_fixture._cuda_step(obs, actions, dones)
```

## Checklist

- [ ] `kernels/myteacher_common.cuh` — agent state with external map/seen pointers
- [ ] `myteacher_cuda.cu` — `init_states_kernel`, `teacher_step_kernel`, pybind11 module
- [ ] `cuda_myteacher_policy.py` — `@register_cuda_teacher("myteacher")`, URI param parsing
- [ ] `sizeof(MyTeacherAgentState)` correct in `_init()` (use `ctypes.sizeof` or hardcode)
- [ ] `tests/rl/test_cuda_myteacher_correctness.py` — compile, sane actions, gameplay
- [ ] `metta lint --fix` passes
- [ ] `metta pytest tests/rl/test_cuda_myteacher_correctness.py -v` passes

## Notes

- Copy `cuda_dinky_policy.py` as the closest template — it has the full runtime-dims pattern
- `PolicyEnvInterface.all_action_names` for the full flat action space (not just `action_names`)
- Tag lookup: try `key`, `type:key`, `type:c:key` variants (see `_get_tag` in existing policies)
- `inv_token_base` from first `inv:*` feature's `.normalization` field
- Vibe IDs from `change_vibe_*` action names in order
- Always test on the sandbox (rl-sandbox-4) — JIT compile takes ~30s on first run
