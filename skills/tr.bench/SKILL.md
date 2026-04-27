---
name: tr.bench
description:
  Benchmark general training throughput on the sandbox using training_perf_benchmark.py. Use when asked to measure SPS,
  run a perf benchmark, compare against a baseline JSON, or check scaling efficiency. Not for teacher-specific
  benchmarks (use /tr.bench-teacher).
disable-model-invocation: false
---

# Training Performance Benchmark

Runs `scripts/training_perf_benchmark.py` on rl-sandbox-4.

## Presets

| Preset        | Timesteps | Purpose                        |
| ------------- | --------- | ------------------------------ |
| `smoke`       | ~500k     | Quick sanity check, ~2 min     |
| `quick`       | ~2M       | Fast iteration, ~5 min         |
| `standard`    | ~10M      | Standard benchmark, ~15 min    |
| `prod_single` | ~50M      | Production single-GPU, ~45 min |

## Step-by-step

### 1. Sync files to sandbox

The sandbox (`rl-sandbox-4`, IP `98.80.15.48`) has no `.git` — rsync changed files:

```bash
rsync -av -e "ssh -i ~/.sky/generated/ssh-keys/rl-sandbox-4.key -o StrictHostKeyChecking=no" \
  metta/ scripts/ packages/ \
  ubuntu@98.80.15.48:/home/ubuntu/metta/ \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.venv'
```

### 2. Run the benchmark

```bash
ssh -i ~/.sky/generated/ssh-keys/rl-sandbox-4.key -o StrictHostKeyChecking=no ubuntu@98.80.15.48 \
  "cd /home/ubuntu/metta && unset CUDA_VISIBLE_DEVICES && export XLA_PYTHON_CLIENT_PREALLOCATE=false && \
   .venv/bin/python scripts/training_perf_benchmark.py \
     --preset standard \
     --output /tmp/bench_result.json \
     --gpu-stats \
   2>&1"
```

With a custom recipe instead of preset:

```bash
   .venv/bin/python scripts/training_perf_benchmark.py \
     --recipe recipes.experiment.cogsguard \
     --recipe-fn train \
     --total-timesteps 10000000 \
     --output /tmp/bench_result.json \
     --gpu-stats
```

Comparing against a baseline:

```bash
   .venv/bin/python scripts/training_perf_benchmark.py \
     --preset standard \
     --baseline /tmp/baseline.json \
     --output /tmp/result.json
```

Scaling efficiency (multi-GPU vs single-GPU baseline):

```bash
   .venv/bin/python scripts/training_perf_benchmark.py \
     --preset standard \
     --scaling-baseline /tmp/single_gpu.json \
     --num-gpus 8
```

### 3. Parse and report

```bash
ssh ... "python3 -c \"
import json; d=json.load(open('/tmp/bench_result.json'))
s=d['summary']
print(f'SPS: {s[\"sps_mean\"]:.0f} (p10={s[\"sps_p10\"]:.0f} p90={s[\"sps_p90\"]:.0f})')
if 'gpu' in d and d['gpu']:
    g=d['gpu']
    print(f'GPU util: {g[\"utilization_mean\"]:.1f}%  mem: {g[\"memory_used_mb_mean\"]:.0f}MB')
\""
```

### 4. Flags

| Flag               | Purpose                                                     |
| ------------------ | ----------------------------------------------------------- |
| `--gpu-stats`      | Print GPU utilization + memory summary                      |
| `--torch-profiler` | Capture Chrome trace (use with `--render-trace` to open it) |
| `--bf16`           | Enable BF16 autocast on training phase                      |
| `--num-gpus N`     | Record GPU count for scaling efficiency calculation         |
| `--phase LABEL`    | Tag this run for phase comparison tracking                  |

## Notes

- Run in background (`run_in_background=true`) — standard bench takes ~15 min
- Always `unset CUDA_VISIBLE_DEVICES` on sandbox
- Sandbox IP: `98.80.15.48`. SSH key: `~/.sky/generated/ssh-keys/rl-sandbox-4.key`
- Compare against an explicit baseline and report variance/median when multiple runs are available; single-run numbers
  are smoke checks, not final evidence.
