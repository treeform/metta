from __future__ import annotations

import random
from typing import Any

import numpy as np
import torch

from metta.sim.simulation_config import SimulationConfig
from metta.tools import play as play_module
from metta.tools.play import PlayTool
from mettagrid import MettaGridConfig
from mettagrid.map_builder.map_builder import HasSeed
from mettagrid.policy.policy import PolicySpec


def _play_tool() -> PlayTool:
    return PlayTool(
        sim=SimulationConfig(suite="test", name="seeded", env=MettaGridConfig.EmptyRoom(num_agents=1)),
        policy_uri="metta://policy/random",
        render="none",
        autostart=True,
    )


def _map_seed(tool: PlayTool) -> int | None:
    map_builder = tool.sim.env.game.map_builder
    assert isinstance(map_builder, HasSeed)
    return map_builder.seed


def test_play_tool_seed_default_sync_uses_normal_preparation_hook() -> None:
    tool = _play_tool().override("seed", 42)

    tool.apply_defaults_and_mutations({"seed": "42"})

    assert tool.system.seed == 42
    assert _map_seed(tool) == 42


def test_play_tool_system_seed_default_sync_uses_normal_preparation_hook() -> None:
    tool = _play_tool().override("system.seed", 7)

    tool.apply_defaults_and_mutations({"system.seed": "7"})

    assert tool.seed == 7
    assert _map_seed(tool) == 7


def test_play_tool_explicit_map_builder_seed_wins() -> None:
    tool = _play_tool().override("seed", 42).override("sim.env.game.map_builder.seed", 99)

    tool.apply_defaults_and_mutations({"seed": "42", "sim.env.game.map_builder.seed": "99"})

    assert tool.system.seed == 42
    assert _map_seed(tool) == 99


def test_play_tool_preconfigured_map_builder_seed_is_preserved() -> None:
    tool = _play_tool().override("seed", 42).override("sim.env.game.map_builder.seed", 99)

    tool.apply_defaults_and_mutations({})

    assert tool.system.seed == 42
    assert _map_seed(tool) == 99


def test_play_tool_seeds_global_rng_from_seed(monkeypatch) -> None:
    samples: list[tuple[float, float, float]] = []

    monkeypatch.setattr(
        play_module,
        "policy_spec_from_uri",
        lambda *_args, **_kwargs: PolicySpec(class_path="mettagrid.policy.random_agent.RandomMultiAgentPolicy"),
    )

    def _capture_rng(*_args: Any, **_kwargs: Any):  # type: ignore[no-untyped-def]
        samples.append((random.random(), float(np.random.rand()), float(torch.rand(1).item())))
        return type("Result", (), {"rewards": [0.0], "steps": 1})(), None

    monkeypatch.setattr(play_module, "run_episode_local", _capture_rng)

    tool = PlayTool(
        sim=SimulationConfig(suite="test", name="seeded", env=MettaGridConfig.EmptyRoom(num_agents=1)),
        policy_uri="metta://policy/random",
        render="none",
        autostart=True,
        seed=42,
    )

    tool.invoke({})
    tool.invoke({})

    assert len(samples) == 2
    assert samples[0] == samples[1]
