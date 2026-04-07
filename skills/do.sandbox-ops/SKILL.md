---
name: do.sandbox-ops
description:
  Inspect, shell into, run commands on, and manage SkyPilot sandboxes with `ssh` and raw `uv run sky ...` commands.
  Use this for normal remote GPU work; prefer mettabox only for legacy `metta0..metta4` container workflows.
---

# Sandbox Ops

## Defaults

- Use `ssh <sandbox-name>` for interactive shells.
- Use `uv run sky status|queue|exec|logs|stop|start|down` for non-interactive sandbox work.
- Assume the repo checkout lives at `/workspace/metta`.

## Core Commands

```bash
uv run sky status --all-users
uv run sky queue relh-sandbox-1 --all-users --skip-finished
ssh relh-sandbox-1
uv run sky exec relh-sandbox-1 -- env -C /workspace/metta git status --short --branch
uv run sky exec relh-sandbox-1 -- nvidia-smi
uv run sky logs relh-sandbox-1 209
uv run sky stop relh-sandbox-1
uv run sky start relh-sandbox-1
uv run sky down relh-sandbox-1
uv run sky launch -c relh-sandbox-1 --no-setup
uv run sky autostop --cancel relh-sandbox-1
```

### Audit finished vs failed runs and relaunch sensible follow-ups

Use this when a numbered sandbox fleet should each be running training, but some are idle and you need to determine
whether they crashed, finished cleanly, or never launched correctly.

1. Check each box for:
   - live `tools/run.py` processes
   - recent `train_dir/<run>/logs/script.log`
   - GPU utilization via `nvidia-smi`
   - tmux launcher sessions
2. Classify the box before touching it:
   - `running`: keep it alone
   - `finished cleanly`: logs show final progress, checkpoint upload, and clean teardown
   - `failed`: logs end in traceback or setup abort
3. Start with `uv run sky queue <cluster> --all-users --skip-finished`, `uv run sky exec <cluster> -- nvidia-smi`, and
   `ssh <cluster>` for tmux and log inspection.
4. When a box is idle, pair with `tr.wandb-inspect` to choose the next recipe instead of re-running the same thing by
   reflex.
5. Prefer recent underexplored `recipes/experiment/` additions from the target author when the user asks for sensible
   subsequent experiments.
6. Relaunch in tmux with an explicit run name, `trainer.total_timesteps`, and any required teacher overrides.
7. If evaluator startup fails only because the remote checkout is dirty, prefer `evaluator.skip_git_check=true` over
   mutating the remote worktree unless the user explicitly asked for a reset.
8. Verify the relaunch passed the previous failure point by checking the new `script.log` or tmux pane, not just tmux
   existence.

Example relaunch shape:

```bash
ssh relh-sandbox-2 "cd /workspace/metta && tmux new-session -d -s memoroid_launch './devops/run.sh recipes.experiment.cogsguard_memoroid.train run=team.memoroid.teacher.5b.20260331 trainer.total_timesteps=5000000000 teacher.policy_uri=metta://policy/<uuid> teacher.execution=env_side teacher.mode=scripted.supervisor.mixed teacher.steps=5000000000 evaluator.skip_git_check=true'"
```

## Guardrails

- Prefer raw `uv run sky ...` over wrapper CLIs for sandbox operations.
- If the target host is `metta0`..`metta4`, stop and switch to `do.mettabox-ops`.
- Use `env -C /workspace/metta` for repo commands so they run inside the checkout.
- Reserve `--gpus ...` on `sky exec` when the command needs a SkyPilot GPU task reservation.
- Verify queue state or logs after detached launches; do not trust submission alone.

## Reference

- If defaults are unclear, read `devops/skypilot/README.md`.
- For training-launch patterns, read `skills/tr.sandbox-train/SKILL.md`.
