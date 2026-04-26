"""Canonical HungerCog recipe bridge."""

from __future__ import annotations

import importlib
from collections.abc import Sequence

from metta.tools.play import PlayTool
from metta.tools.train import TrainTool
from mettagrid.renderer.renderer import RenderMode

OPTIONAL_EXTRA = "hungercog"


def play(
    policy_uri: str | None = None,
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | str | None = None,
    render: RenderMode = "none",
    autostart: bool = True,
) -> PlayTool:
    play_hungercog = importlib.import_module("hungercog.recipe").play
    return play_hungercog(
        policy_uri=policy_uri,
        num_agents=num_agents,
        cogs=cogs,
        max_steps=max_steps,
        variants=variants,
        render=render,
        autostart=autostart,
    )


def train(
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | str | None = None,
) -> TrainTool:
    train_hungercog = importlib.import_module("hungercog.recipe").train
    return train_hungercog(
        num_agents=num_agents,
        cogs=cogs,
        max_steps=max_steps,
        variants=variants,
    )
