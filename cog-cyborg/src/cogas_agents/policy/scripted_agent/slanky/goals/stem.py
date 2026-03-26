"""Stem goal — select a role based on map and team state."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from mettagrid.simulator import Action

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext


class SelectRoleGoal(Goal):
    """Evaluate map + team inventory to select a role.

    Once a role is selected, the agent's goal list is replaced with
    the selected role's goal list. This is a one-time decision.
    """

    name = "SelectRole"

    def __init__(self, role_goal_lists: dict | None = None) -> None:
        """
        Args:
            role_goal_lists: Deprecated, ignored. Roles are now vibe-driven.
        """
        self._selected = False

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        return self._selected

    def execute(self, ctx: SlankyContext) -> Action:
        role = self._select_role(ctx)
        ctx.blackboard["selected_role"] = role
        ctx.blackboard["change_role"] = role
        self._selected = True

        if ctx.trace:
            ctx.trace.activate(self.name, f"selected={role}")

        return Action(name="noop")

    def _select_role(self, ctx: SlankyContext) -> str:
        """Distribute roles by agent_id: 5 miners, 5 aligners."""
        agent_id = ctx.agent_id
        if agent_id < 5:
            return "miner"
        return "aligner"
