"""Canonical Overcogged recipe bridge."""

from __future__ import annotations

import importlib
from collections.abc import Sequence

from metta.tools.play import PlayTool
from mettagrid.renderer.renderer import RenderMode

OPTIONAL_EXTRA = "overcogged"


def play(
    policy_uri: str | None = None,
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | str | None = None,
    autostart: bool = True,
    render: RenderMode | None = None,
) -> PlayTool:
    play_overcogged = importlib.import_module("overcogged.recipe").play
    return play_overcogged(
        policy_uri=policy_uri,
        num_agents=num_agents,
        cogs=cogs,
        max_steps=max_steps,
        variants=variants,
        autostart=autostart,
        render=render,
    )
