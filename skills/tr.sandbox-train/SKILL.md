---
name: tr.sandbox-train
description:
  Use when launching or repairing a Metta training run on a SkyPilot sandbox, especially when dirty /workspace state,
  missing Python envs, list-override quoting, or misleading SkyPilot job status make ad-hoc launches unreliable.
---

# Sandbox Train

Launch training on a SkyPilot sandbox by staging the exact git ref, dry-running the real command, launching detached,
and verifying inner trainer logs.

**Announce at start:** "I'm using tr.sandbox-train: I'll pick a clean sandbox, stage the branch, dry-run the launch,
then verify trainer logs."

## Workflow

1. Pick an idle sandbox with no active queue.
2. Inspect `/workspace/metta`. If it is dirty, reset only with explicit user approval.
3. Fetch and check out the exact branch in `/workspace/metta`.
4. Run `uv sync --locked` on the sandbox.
5. Dry-run the exact `devops/run.sh` command with `--gpus L4:4`.
6. Launch detached with explicit `NUM_GPUS` and `MASTER_PORT`.
7. Verify inner trainer startup/progress from `sky logs`, not just SkyPilot job status.

## Commands

```bash
for s in sandbox-{1..7}; do
  echo "== $s =="
  uv run sky queue "$s" --all-users --skip-finished || true
done

CLUSTER=sandbox-6
BRANCH=$(git branch --show-current)
uv run sky exec "$CLUSTER" --gpus L4:4 -- env -C /workspace/metta git status --short --branch
uv run sky exec "$CLUSTER" --gpus L4:4 -- env -C /workspace/metta git fetch origin "$BRANCH"
uv run sky exec "$CLUSTER" --gpus L4:4 -- env -C /workspace/metta git checkout -B "$BRANCH" "origin/$BRANCH"
uv run sky exec "$CLUSTER" --gpus L4:4 -- \
  env -C /workspace/metta PATH=/home/ubuntu/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  uv sync --locked
```

Dry-run and launch shape:

```bash
MASTER_PORT=12465
uv run sky exec "$CLUSTER" --gpus L4:4 -- \
  env -C /workspace/metta NUM_GPUS=4 MASTER_PORT="$MASTER_PORT" \
  ./devops/run.sh <recipe.train> --dry-run run=sandbox_probe trainer.total_timesteps=256

RUN=<run_name>.$(date +%Y%m%d%H%M)
MASTER_PORT=12466
uv run sky exec "$CLUSTER" -d --gpus L4:4 -- \
  env -C /workspace/metta NUM_GPUS=4 MASTER_PORT="$MASTER_PORT" \
  ./devops/run.sh <recipe.train> run="$RUN" trainer.total_timesteps=<timesteps>
```

Use indexed overrides like `variants.0=... variants.1=...`; quoted JSON lists can be mangled by `sky exec`.

Operational caveats:

- Prefer separate `sky exec` commands; `bash -lc 'a && b && c'` is brittle here.
- Always pass `--gpus L4:4` on dry-run and launch tasks. Without a task GPU reservation, editable CUDA builds like
  `pufferlib-core` can fail while inferring arch flags.
- On SkyPilot distributed runs, `config.json` may show `evaluator.evaluate_local=false`. Sandbox training does not
  validate isolated checkpoint loading; use a separate local smoke or explicit eval command for that path.

## Verify

```bash
uv run sky queue "$CLUSTER" --all-users --skip-finished
uv run sky logs "$CLUSTER" <job_id>
```

Look for distributed ranks on `cuda:0..N`, policy creation/DDP wrapping, rank-0 config save, W&B init, or early training
progress. SkyPilot `SUCCEEDED` alone is not proof that training succeeded.

## Integration

- **Uses:** `do.sandbox-ops`, `tr.run-recipe`
- **Pairs with:** `tr.checkpoint-find`, `cg.submit`, `cf.bop-it`
- **Called by:** `tr.perf-eval`
