# Scripted Agent Registry

This snapshot mirrors the short-name registry in `cogames_agents.policy.scripted_registry`. Each entry maps to
`metta://policy/<short_name>`.

Regenerate the list with:

```bash
uv run python -c "from cogames_agents.policy.scripted_registry import list_scripted_agent_names; print(list_scripted_agent_names())"
```

## Baselines and demos (Python)

- `baseline` - BaselinePolicy (exploration + gathering)
- `tiny_baseline` - DemoPolicy (minimal baseline)

## Goal-tree variants (Python)

- `buggy` - BuggyPolicy goal-tree variant with shared entity map
- `cranky` - CrankyPolicy goal-tree variant with tiled team role distribution

## Nim multi-agent baselines

- `thinky` - Nim Thinky policy
- `race_car` - Nim RaceCar policy
- `nim_random` - Nim random policy
- `nlanky` - Nim goal-tree scripted policy

## CogsGuard (Nim)

- `role_nim` - Nim multi-role policy
- `alignall` - Nim align-all policy

## CogsGuard (Python)

- `role` - Python multi-role policy
- `wombo` - Generalist multi-role policy
- `cogsguard_control` - Control variant
- `cogsguard_targeted` - Targeted variant
- `cogsguard_v2` - V2 variant
- `teacher` - Teacher wrapper over Nim multi-role

## Canonical Tutorial Roles (cogames)

- `miner`, `scout`, `aligner`, `scrambler` are registered in `cogames.policy.role_policies`.

## Out Of Scope For This Registry

`cogames_agents.policy.bitworld_among_them` defines additional BitWorld
AmongThem policy short names. Those policies are discovered through the general
policy loader, not through `cogames_agents.policy.scripted_registry`, which only
scans `scripted_agent/` and `nim_agents/`.
