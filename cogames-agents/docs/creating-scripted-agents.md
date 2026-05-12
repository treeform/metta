# Creating Scripted Agents

This guide shows how to add a Python scripted policy to `cogames-agents`.
Scripted policies are deterministic `MultiAgentPolicy` implementations that can
be used with `cogames play`, `cogames run`, `cogames scrimmage`, and training
teacher configurations.

For a generated starter file outside this package, use:

```bash
uv run cogames tutorial make-policy --scripted -o my_scripted_policy.py
```

For a policy that ships from `cogames-agents`, follow the package pattern below.

## Package Layout

```text
cogames-agents/src/cogames_agents/policy/
|-- scripted_registry.py
|-- scripted_agent/
|   |-- baseline_agent.py
|   |-- demo_policy.py
|   |-- types.py
|   |-- utils.py
|   |-- common/
|   |-- buggy/
|   |-- cranky/
|   `-- cogsguard/
`-- nim_agents/
```

`scripted_registry.py` discovers Python and Nim policies by scanning
`scripted_agent/` and `nim_agents/` for classes with literal `short_names`
attributes.

## Core Interfaces

Scripted policies use these classes from `mettagrid.policy.policy`:

| Class                    | Purpose                                                                   |
| ------------------------ | ------------------------------------------------------------------------- |
| `MultiAgentPolicy`       | Top-level policy object used by the loader.                               |
| `StatefulPolicyImpl[S]`  | Per-agent controller with persistent state.                                |
| `StatefulAgentPolicy[S]` | Glue wrapper that stores state and exposes the per-agent `step` interface. |

The normal structure is one `MultiAgentPolicy` plus one
`StatefulPolicyImpl` class. The top-level policy caches one
`StatefulAgentPolicy` per agent id.

## Minimal Policy

Create `cogames-agents/src/cogames_agents/policy/scripted_agent/my_agent.py`:

```python
from __future__ import annotations

from dataclasses import dataclass

from mettagrid.policy.policy import MultiAgentPolicy, StatefulAgentPolicy, StatefulPolicyImpl
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action
from mettagrid.simulator.interface import AgentObservation


@dataclass
class MyAgentState:
    agent_id: int
    step_count: int = 0


class MyAgentImpl(StatefulPolicyImpl[MyAgentState]):
    def __init__(self, policy_env_info: PolicyEnvInterface, agent_id: int) -> None:
        self._policy_env_info = policy_env_info
        self._agent_id = agent_id

    def initial_agent_state(self) -> MyAgentState:
        return MyAgentState(agent_id=self._agent_id)

    def step_with_state(
        self,
        obs: AgentObservation,
        state: MyAgentState,
    ) -> tuple[Action, MyAgentState]:
        del obs
        state.step_count += 1
        return Action(name="noop"), state


class MyPolicy(MultiAgentPolicy):
    short_names = ["my_agent"]

    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cpu") -> None:
        super().__init__(policy_env_info, device=device)
        self._agent_policies: dict[int, StatefulAgentPolicy[MyAgentState]] = {}

    def agent_policy(self, agent_id: int) -> StatefulAgentPolicy[MyAgentState]:
        if agent_id not in self._agent_policies:
            self._agent_policies[agent_id] = StatefulAgentPolicy(
                MyAgentImpl(self._policy_env_info, agent_id),
                self._policy_env_info,
                agent_id=agent_id,
            )
        return self._agent_policies[agent_id]
```

Then verify discovery:

```bash
uv run python -c "from cogames_agents.policy.scripted_registry import list_scripted_agent_names; print(list_scripted_agent_names())"
```

`my_agent` should appear in the tuple.

## URI Parameters

Policy URI query parameters are passed to `MultiAgentPolicy.__init__` as keyword
arguments. Accept typed parameters explicitly when the supported surface is
known:

```python
class MyPolicy(MultiAgentPolicy):
    short_names = ["my_agent"]

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cpu",
        hold_ticks: int | str = 4,
    ) -> None:
        super().__init__(policy_env_info, device=device)
        self._hold_ticks = int(hold_ticks)
```

Use it as:

```text
metta://policy/my_agent?hold_ticks=8
```

Avoid broad `dict.get`-style parameter handling for production policies. Make
the supported knobs explicit and let invalid inputs fail during initialization.

## Testing Locally

Run the policy by class path while developing:

```bash
uv run cogames play -m arena \
  -p class=cogames_agents.policy.scripted_agent.my_agent.MyPolicy \
  -c 1 \
  -s 200 \
  -r log
```

After the short name is registered, use:

```bash
uv run cogames play -m arena -p my_agent -c 1 -s 200 -r log
uv run cogames scrimmage -m arena -p my_agent -e 3 -s 500 --format json
```

Focused tests:

```bash
uv run pytest -q cogames-agents/tests/test_scripted_registry.py
uv run pytest -q cogames-agents/tests/test_scripted_policies.py
```

If your policy touches CogsGuard role behavior, also run:

```bash
uv run pytest -q cogames-agents/tests/test_cogsguard_roles.py
uv run pytest -q cogames-agents/tests/test_cogsguard_guardrails.py
```

## Existing Patterns To Reuse

- `demo_policy.py`: smallest readable resource-loop policy.
- `baseline_agent.py`: phase-based gather, assemble, deliver, and recharge
  behavior with map memory and pathfinding.
- `cogsguard/policy.py`: multi-agent role policy using vibes, shared
  coordinator state, and role-specific implementations.
- `buggy/` and `cranky/`: goal-tree variants with role-specific goal lists.
- `cogsguard/AGENTS.md`: debugging workflow for CogsGuard scripted policy
  failures.

## CogsGuard Role Parameters

The main CogsGuard policy is `metta://policy/role`.

```text
metta://policy/role?miner=4&scrambler=2&gear=1
metta://policy/role?role_cycle=aligner,miner,scrambler,scout
metta://policy/role?role_order=aligner,miner,aligner,miner,scout
metta://policy/role?evolution=1
```

Tutorial fixed-role policies (`miner`, `scout`, `aligner`, `scrambler`) live in
the core `cogames` package. Use `role_order` or `role_cycle` when you want the
`cogames-agents` CogsGuard implementation to run fixed roles.

## Registration Checklist

- The policy class subclasses `MultiAgentPolicy`.
- The class has a literal `short_names = ["name"]` assignment.
- The short name appears in `list_scripted_agent_names()`.
- `agent_policy(agent_id)` returns a `StatefulAgentPolicy`.
- The policy works in `cogames play` with `-r log`.
- The policy has focused tests for any new behavior or contract.
