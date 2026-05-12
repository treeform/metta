# cogames-agents

Optional scripted policies, Nim-backed policies, diagnostics, and reusable
agent-building utilities for CoGames. Use this package for quick baselines,
play/eval smoke tests, teacher policies, scripted CogsGuard agents, and the
generic Cyborg agent runtime.

The package requires Python 3.12 and is part of the Metta `uv` workspace. Its
runtime dependencies are declared in `pyproject.toml`.

## Scripted Policy Registry

The registry at `cogames_agents.policy.scripted_registry` maps policy
`short_names` to `metta://policy/<short_name>` URIs. Scripted agents and teacher
policies share these identifiers, so the same name works for play, evaluation,
and teacher policy URIs.

To list the current names from the checkout:

```bash
uv run python -c "from cogames_agents.policy.scripted_registry import list_scripted_agent_names; print(list_scripted_agent_names())"
```

Current registered names:

- Python baselines and demos: `baseline`, `tiny_baseline`
- Python goal-tree variants: `buggy`, `cranky`
- CogsGuard Python policies: `role`, `wombo`, `cogsguard_control`,
  `cogsguard_targeted`, `cogsguard_v2`, `teacher`
- Nim policies: `alignall`, `nim_random`, `nlanky`, `race_car`, `role_nim`,
  `thinky`

For the full registry snapshot and source modules, see
`docs/scripted-agent-registry.md`.

Tutorial role specialists (`miner`, `scout`, `aligner`, `scrambler`) are
canonical in `cogames`, not this package. For the teacher policy, pass
`role_vibes` as a comma-separated list:

```text
metta://policy/teacher?role_vibes=miner,scout
```

Fixed-role mixes and explicit orderings are configured through `role`
parameters:

```text
metta://policy/role?role_cycle=aligner,miner,scrambler,scout
metta://policy/role?role_order=aligner,miner,aligner,miner,scout
```

## Cyborg Framework

The reusable two-loop Cyborg framework lives in `cogames_agents.cyborg`.
It provides a game-agnostic runtime for agents with a fast symbolic
perception-to-action loop and a slower strategy loop that emits typed mode
directives.

- Architecture and API reference: `coborg_framework/README.md`
- Python quickstart: `coborg_framework/PYTHON_FRAMEWORK.md`
- Runnable toy example: `coborg_framework/examples/toy_grid_agent.py`

## Recipe Usage

The `recipes.experiment.scripted_agents` recipe accepts scripted policy names:

```bash
./tools/run.py recipes.experiment.scripted_agents.play agent=thinky suite=cvc_arena
./tools/run.py recipes.experiment.scripted_agents.play agent=role suite=cogsguard
```

The `role` policy also accepts direct CogsGuard recipe parameters:

```bash
./tools/run.py recipes.experiment.cogsguard.play \
  'policy_uri=metta://policy/role?gear=8' \
  render=log \
  max_steps=200
```

## Supervisor Action Contract

When used as supervisors, `cogames-agents` policies emit split-action labels in
one canonical space:

- Primary actions: `[0, len(action_names))`
- Vibe actions: `[len(action_names), len(action_names) + len(vibe_action_names))`

This matches `PolicyEnvInterface` action ordering
(`[*action_names, *vibe_action_names]`) and the `MettaGridPufferEnv`
split-action supervisor path.

## Documentation

Start with `docs/README.md` for the documentation map. The most commonly used
references are:

- `docs/scripted-agent-registry.md` for current policy names.
- `docs/creating-scripted-agents.md` for adding a new Python scripted policy.
- `src/cogames_agents/policy/scripted_agent/README.md` for implementation
  structure.
- `src/cogames_agents/policy/scripted_agent/cogsguard/README.md` for CogsGuard
  role policy behavior.
- `scripts/README.md` for benchmark and diagnostic scripts.
- `COGAMES_SUBMISSION.md` for uploading Nim-backed scripted policies.
