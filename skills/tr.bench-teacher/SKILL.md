---
name: tr.bench-teacher
description:
  Benchmark a CUDA teacher against baseline on the sandbox. Use when asked to benchmark a teacher,
  measure teacher overhead, run a teacher fitness check, or compare teachers. Accepts a teacher spec
  and optional mode (fitness = fast pass/fail, compare = full run). Default mode is compare.
disable-model-invocation: false
---

# Teacher Benchmark

Runs `scripts/teacher_bench.py` on rl-sandbox-4 for a given teacher configuration.

## Two modes

- **compare** (default): full multi-run (~30 min). Baseline + teacher, prints unified table.
- **fitness**: fast pass/fail (~10 min). Did it crash? Is throughput within threshold?

## Setup

Standard sandbox: `rl-sandbox-4` (g6.48xlarge, 8× L4). SSH key at `~/.sky/generated/ssh-keys/rl-sandbox-4.key`, IP at `~/.ssh/config` (host `rl-sandbox-4`).

Sandbox metta dir: `/home/ubuntu/metta` — mounted via SkyPilot, NOT a git repo. Push locally and rsync the changed files.

## Step-by-step

### 1. Push branch and sync files

```bash
git push origin <current-branch>

# Rsync changed files (not git pull — sandbox has no .git)
rsync -av -e "ssh -i ~/.sky/generated/ssh-keys/rl-sandbox-4.key -o StrictHostKeyChecking=no" \
  metta/ packages/ scripts/ \
  ubuntu@<sandbox-ip>:/home/ubuntu/metta/ \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.venv'
```

Or for CUDA teacher files specifically:
```bash
rsync -av -e "ssh -i ~/.sky/generated/ssh-keys/rl-sandbox-4.key -o StrictHostKeyChecking=no" \
  metta/rl/training/cuda_teacher/ \
  ubuntu@98.80.15.48:/home/ubuntu/metta/metta/rl/training/cuda_teacher/
```

### 2. Run the benchmark

For **compare** mode:
```bash
ssh -i ~/.sky/generated/ssh-keys/rl-sandbox-4.key -o StrictHostKeyChecking=no ubuntu@98.80.15.48 \
  "cd /home/ubuntu/metta && unset CUDA_VISIBLE_DEVICES && \
   .venv/bin/python scripts/teacher_bench.py compare \
     --recipe recipes.experiment.cogsguard \
     --recipe-fn train \
     --total-timesteps 10000000 \
     --teacher '<LABEL>:<URI>' \
     --output /tmp/bench_result.json \
     --gpu-stats \
   2>&1"
```

For **fitness** mode (faster, pass/fail):
```bash
  .venv/bin/python scripts/teacher_bench.py fitness \
    --recipe recipes.experiment.cogsguard \
    --recipe-fn train \
    --teacher '<LABEL>:<URI>' \
    --output /tmp/bench_result.json
```

Teacher spec format: `label:uri` or `label:execution:uri`
- `cuda_dinky:metta://policy/dinky`
- `cuda_dinky:metta://policy/dinky?map_w=88&map_h=88`
- `nim_planky:env_side:cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy`

Multiple teachers: repeat `--teacher` flag.

### 3. Parse results

```bash
ssh ... "python3 -c \"
import json; d=json.load(open('/tmp/bench_result.json'))
for r in d['runs']:
    t=r.get('teacher_time_mean'); t_str=f'{t*1000:.1f}ms' if t else 'n/a'
    print(f\"{r['label']}: sps={r['sps_mean']:.0f} teacher={t_str} crashed={r['crashed']}\")
\""
```

### 4. Report back

Print a table:
```
Teacher              SPS      vs baseline   teacher ms   crashed
─────────────────────────────────────────────────────────────────
(no teacher)         43,263   —             —            False
cuda_dinky 88×88     35,983   83%           n/a          False
```

## Notes

- Run benchmarks in the background with `run_in_background=true` — they take 10–30 min
- Always `unset CUDA_VISIBLE_DEVICES` before running (sky exec sets it to empty string)
- Sandbox IP: `98.80.15.48` (rl-sandbox-4). Check `~/.ssh/config` if this changes.
- If the sandbox has an outdated mettagrid, reinstall: `ssh ... ".venv/bin/pip install -e packages/mettagrid --no-build-isolation -q"`
- `XLA_PYTHON_CLIENT_PREALLOCATE=false` prevents JAX from pre-allocating GPU memory
