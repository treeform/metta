---
name: tr.perf-eval
description:
  Use when benchmarking training SPS/perf for branch vs main on a SkyPilot sandbox, and when results must be safe to
  publish in PR titles/descriptions. Use mettabox only for legacy or historical comparisons.
---

# Perf Eval

## Overview

Run a reproducible branch-vs-main performance comparison on one SkyPilot sandbox, then update PR metadata only if the
result passes freshness and parity checks.

**Announce at start:** "Running perf eval with strict parity checks first, then baseline, branch run, and publish."

## Step 1: Preflight

- One active benchmark per sandbox. If the sandbox is busy, stop and choose another sandbox.

```bash
uv run sky status --all-users
uv run sky queue <cluster> --all-users --skip-finished
uv run sky exec <cluster> -- nvidia-smi
```

- Use the canonical training entrypoint only:
  - `uv run ./tools/run.py recipes.experiment.cogsguard.train ...`
  - Avoid alias drift (`train cogsguard`, `cogsguard.train`) for publishable benchmarks.

## Step 2: Branch Freshness Against Current Main

```bash
MAIN_SHA=$(gh api repos/Metta-AI/metta/commits/main --jq .sha)
TOKEN=$(gh auth token)
uv run sky exec <cluster> -- env -C /workspace/metta \
  git fetch https://x-access-token:${TOKEN}@github.com/Metta-AI/metta.git \
  +refs/heads/main:refs/remotes/origin/main +refs/heads/<branch>:refs/remotes/origin/<branch>
uv run sky exec <cluster> -- env -C /workspace/metta \
  bash -lc "test \"\$(git rev-parse origin/main)\" = \"$MAIN_SHA\""
uv run sky exec <cluster> -- env -C /workspace/metta \
  bash -lc "test \"\$(git merge-base origin/<branch> origin/main)\" = \"\$(git rev-parse origin/main)\""
```

- Treat this as a hard gate, not a best-effort check.
- If `origin/main != MAIN_SHA`, stop and refetch until they match.
- Reject stale branches. Prefer merge-tested refs with `merge-base(branch, main) == MAIN_SHA`.

### Freshness Invariant

All publishable numbers must satisfy:

- `MAIN_SHA` is captured from GitHub immediately before the benchmark set.
- Baseline runs at `origin/main == MAIN_SHA`.
- Branch run uses a branch with `merge-base(branch, main) == MAIN_SHA`.
- Re-check `MAIN_SHA` between baseline and branch run. If it changed, abort and restart the set.

## Step 3: Baseline Run

```bash
uv run sky exec <cluster> -- env -C /workspace/metta git checkout --detach origin/main
uv run sky exec <cluster> -d --gpus L4:4 -- \
  env -C /workspace/metta NUM_GPUS=4 MASTER_PORT=12466 \
  ./devops/run.sh recipes.experiment.cogsguard.train \
  run=<baseline_run> trainer.total_timesteps=6291456
while uv run sky queue <cluster> --all-users --skip-finished | rg -q "<baseline_run>"; do sleep 30; done
```

Then immediately re-check main freshness before launching the branch:

```bash
test "$(gh api repos/Metta-AI/metta/commits/main --jq .sha)" = "$MAIN_SHA" || { echo "main moved; restart benchmark set"; exit 1; }
```

## Step 4: Branch Run

```bash
uv run sky exec <cluster> -- env -C /workspace/metta git checkout --detach origin/<branch>
uv run sky exec <cluster> -d --gpus L4:4 -- \
  env -C /workspace/metta NUM_GPUS=4 MASTER_PORT=12467 \
  ./devops/run.sh recipes.experiment.cogsguard.train \
  run=<pr_run> trainer.total_timesteps=6291456
```

## Step 5: Extract SPS And Check Parity

- First choice: parse epoch lines from `train_dir/<run>/logs/script.log`.
- Fallback: `checkpoints/trainer_state.pt` stopwatch checkpoints.
- Verify parity in both `config.json` files:
  - `training_env.num_workers`, `training_env.vectorization`, `training_env.async_factor`
  - `trainer.batch_size`, `trainer.minibatch_size`, `trainer.total_timesteps`

## Step 6: Sanity Gate Before Publish

- Do not publish if any condition fails:
  - branch behind current main
  - `MAIN_SHA` drifted between baseline and branch run
  - config mismatch
  - concurrent workload on the same sandbox during the run
  - suspicious magnitude for a non-perf PR
- Treat single-seed or single-run results as provisional. If the result is near the decision threshold, rerun with
  additional seeds/runs before making a final claim.

When invalid, mark the result non-comparable and rerun after fixing freshness or parity.

## Known Failure Patterns

- Large negative deltas on non-perf PRs usually indicate stale branch freshness or mismatched runtime config.
- Sandbox `origin/main` can be stale if HTTPS fetch auth is missing; use authenticated fetch before every benchmark set.
- Concurrent sessions on the same sandbox contaminate SPS; treat sandbox exclusivity as mandatory.
- Some runs lack rich epoch logging in `script.log`; `trainer_state.pt` checkpoint timing is the reliable fallback.
- Command-shape drift causes confusion; keep one canonical training entrypoint for publishable comparisons.
- Benchmark reruns after bug fixes should keep seeds, checkpoints, and runtime settings fixed; publish commands,
  artifacts, and a go/no-go conclusion.

## Step 7: Publish To PR

- Include at the top of the PR body:
  - command, sandbox, baseline run/commit, branch run/commit
  - epoch 1/2/3 ksps and deltas
  - epoch 2+3 average delta
- Update the title with a short epoch-3 delta only after sanity passes.

## Step 8: Update Perf Scorecard

After publishing to the PR, update the perf scorecard with:

```text
/tr.perf-scorecard
```

Provide PR number, config (for example `L4x4, sky exec`), baseline commit, epoch window, N, delta %, and status.

## Legacy Mettabox Variant

Use mettabox only when a historical comparison requires the old containerized path or the user explicitly asks for it.
Translate the same freshness and parity checks through `./devops/mettabox/cli.py`; do not default to it for new runs.

## Quick Reference

- Sandbox busy check: `uv run sky queue <cluster> --all-users --skip-finished`
- Repo status: `uv run sky exec <cluster> -- env -C /workspace/metta git status --short --branch`
- Detached launch:
  `uv run sky exec <cluster> -d --gpus L4:4 -- env -C /workspace/metta NUM_GPUS=4 MASTER_PORT=... ./devops/run.sh ...`
- Log follow-up: `uv run sky logs <cluster> <job_id>`
- Set `CUDA_VISIBLE_DEVICES` explicitly for publishable sandbox runs when GPU visibility needs to be deterministic.

## Integration

**Uses:** `do.sandbox-ops` **Pairs with:** `tr.perf-scorecard`, `tr.wandb-inspect`, `n.debug-jobs`, `n.monitor-infra`
