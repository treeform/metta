# Scripted Agent Policies

This package contains the Python scripted-policy implementations shipped by
`cogames-agents`. These policies are used for local play, evaluation smoke
tests, teacher behavior, diagnostics, and CogsGuard scripted baselines.

For the current short-name list, use `../../../../docs/scripted-agent-registry.md`
or run:

```bash
uv run python -c "from cogames_agents.policy.scripted_registry import list_scripted_agent_names; print(list_scripted_agent_names())"
```

## Current Layout

```text
scripted_agent/
|-- baseline_agent.py            # BaselinePolicy, short name: baseline
|-- demo_policy.py                # DemoPolicy, short name: tiny_baseline
|-- pathfinding.py                # Shared pathfinding helpers
|-- types.py                      # Baseline state, phases, observation models
|-- utils.py                      # Observation and action helper functions
|-- common/                       # Shared role, geometry, entity, and trace helpers
|-- buggy/                        # BuggyPolicy, goal-tree variant
|-- cranky/                       # CrankyPolicy, goal-tree variant
`-- cogsguard/                    # CogsGuard role policies and diagnostics
```

Nim-backed policies live next to this package in
`cogames_agents.policy.nim_agents`.

## Policy Families

| Short name             | Implementation                         | Notes                                      |
| ---------------------- | -------------------------------------- | ------------------------------------------ |
| `baseline`             | `baseline_agent.BaselinePolicy`        | Phase-based gather, assemble, deliver loop |
| `tiny_baseline`        | `demo_policy.DemoPolicy`               | Small readable demo policy                 |
| `buggy`                | `buggy.policy.BuggyPolicy`             | Goal-tree variant with shared entity map   |
| `cranky`               | `cranky.policy.CrankyPolicy`           | Goal-tree variant with tiled roles         |
| `role`                 | `cogsguard.policy.CogsguardPolicy`     | Main Python CogsGuard multi-role policy    |
| `wombo`                | `cogsguard.policy.CogsguardWomboPolicy` | CogsGuard generalist variant              |
| `cogsguard_control`    | `cogsguard.control_agent.CogsguardControlAgent` | Phase-aware control variant       |
| `cogsguard_targeted`   | `cogsguard.targeted_agent.CogsguardTargetedAgent` | Targeted role variant             |
| `cogsguard_v2`         | `cogsguard.v2_agent.CogsguardV2Agent`  | Tuned initial role allocation              |
| `teacher`              | `cogsguard.teacher.CogsguardTeacherPolicy` | Teacher wrapper over Nim CogsGuard     |

## Core Interfaces

Scripted policies use the `mettagrid.policy.policy` interfaces:

| Class                    | Purpose                                                                      |
| ------------------------ | ---------------------------------------------------------------------------- |
| `MultiAgentPolicy`       | Top-level policy object. It owns per-agent policies and exposes `agent_policy`. |
| `StatefulPolicyImpl[S]`  | Per-agent implementation with `initial_agent_state` and `step_with_state`.     |
| `StatefulAgentPolicy[S]` | Wrapper that stores state and adapts a `StatefulPolicyImpl` to `AgentPolicy`.  |

The standard pattern is:

1. Define a state dataclass.
2. Implement `StatefulPolicyImpl.initial_agent_state`.
3. Implement `StatefulPolicyImpl.step_with_state`.
4. Wrap the implementation in a `MultiAgentPolicy`.
5. Put a literal `short_names = [...]` attribute on the policy class.

The registry scans `scripted_agent/` and `nim_agents/` with AST parsing. It does
not import policy modules during discovery, so `short_names` must be a literal
list or tuple in the class body.

## Baseline Policy Pattern

`BaselinePolicy` uses `SimpleAgentState` and a small phase machine:

- `GATHER`: discover extractors and collect missing resources.
- `ASSEMBLE`: use the hub when the heart recipe inputs are available.
- `DELIVER`: deliver carried hearts to the chest.
- `RECHARGE`: recover energy before continuing.

It also tracks discovered structures, extractor state, occupancy, movement
history, and pathfinding cache. Use it when you want a readable baseline for
resource-loop behavior.

## CogsGuard Role Pattern

The main CogsGuard policy is `metta://policy/role`. It uses in-game vibes to
select role behavior:

| Vibe        | Behavior                                               |
| ----------- | ------------------------------------------------------ |
| `gear`      | Select a role through the coordinator, then change vibe |
| `miner`     | Acquire miner gear and mine resources                  |
| `scout`     | Acquire scout gear and explore                         |
| `aligner`   | Acquire aligner gear, get hearts, align junctions      |
| `scrambler` | Acquire scrambler gear, get hearts, scramble junctions |
| `default`   | Idle or neutral interaction state                      |
| `heart`     | Idle or heart interaction state                        |

Useful URI forms:

```text
metta://policy/role?miner=4&scrambler=2&gear=1
metta://policy/role?role_cycle=aligner,miner,scrambler,scout
metta://policy/role?role_order=aligner,miner,aligner,miner,scout
metta://policy/role?evolution=1
```

The detailed CogsGuard role-policy reference lives in `cogsguard/README.md`.

## Adding A New Python Policy

Use `docs/creating-scripted-agents.md` for the full guide. The minimal shape is:

```python
from mettagrid.policy.policy import MultiAgentPolicy, StatefulAgentPolicy, StatefulPolicyImpl
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action
from mettagrid.simulator.interface import AgentObservation

from cogames_agents.policy.scripted_agent.types import SimpleAgentState


class MyAgentImpl(StatefulPolicyImpl[SimpleAgentState]):
    def __init__(self, policy_env_info: PolicyEnvInterface, agent_id: int) -> None:
        self._policy_env_info = policy_env_info
        self._agent_id = agent_id

    def initial_agent_state(self) -> SimpleAgentState:
        return SimpleAgentState(agent_id=self._agent_id)

    def step_with_state(
        self,
        obs: AgentObservation,
        state: SimpleAgentState,
    ) -> tuple[Action, SimpleAgentState]:
        del obs
        state.step_count += 1
        return Action(name="noop"), state


class MyPolicy(MultiAgentPolicy):
    short_names = ["my_agent"]

    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cpu") -> None:
        super().__init__(policy_env_info, device=device)
        self._agent_policies: dict[int, StatefulAgentPolicy[SimpleAgentState]] = {}

    def agent_policy(self, agent_id: int) -> StatefulAgentPolicy[SimpleAgentState]:
        if agent_id not in self._agent_policies:
            self._agent_policies[agent_id] = StatefulAgentPolicy(
                MyAgentImpl(self._policy_env_info, agent_id),
                self._policy_env_info,
                agent_id=agent_id,
            )
        return self._agent_policies[agent_id]
```

## Local Validation

Useful focused checks:

```bash
uv run pytest -q cogames-agents/tests/test_scripted_registry.py
uv run pytest -q cogames-agents/tests/test_scripted_policies.py
uv run pytest -q cogames-agents/tests/test_cogsguard_roles.py
```

Useful smoke runs:

```bash
uv run cogames play -m arena -p baseline -c 1 -s 200 -r log
uv run cogames play -m arena -p role -c 8 -s 200 -r log
uv run cogames scrimmage -m arena -p role -e 3 -s 500 --format json
```

For CogsGuard-specific diagnostics, see `cogsguard/AGENTS.md` and
`../../../../docs/scripted-baselines-howto.md`.
