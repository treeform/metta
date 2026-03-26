"""GetGearGoal — navigate to a station to acquire gear.

In mettagrid 0.16.5, gear is dispensed by bumping the team's station
(e.g. type_contains="miner" or "aligner") if the team has enough resources.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from cogas_agents.policy.scripted_agent.slanky.navigator import _manhattan, _move_toward
from mettagrid.simulator import Action

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext


class GetGearGoal(Goal):
    """Navigate to a station to acquire gear for a role.

    If the team lacks resources to produce gear, the station won't give any.
    Checks team resources before attempting, to avoid wasting time bumping
    a station that can't dispense gear.
    """

    # How many bump attempts at dist=1 before exploring for another route
    MAX_BUMPS_AT_STATION = 5
    # How many total steps trying to get gear before giving up temporarily
    MAX_TOTAL_ATTEMPTS = 40
    # How many steps to wait before trying again
    RETRY_INTERVAL = 80

    def __init__(
        self,
        gear_attr: str,
        station_type: str,
        goal_name: str,
        gear_cost: dict[str, int] | None = None,
        min_step: int = 0,
        max_step: int = 0,
    ) -> None:
        self.name = goal_name
        self._gear_attr = gear_attr  # e.g. "miner_gear"
        self._station_type = station_type  # e.g. "miner"
        self._gear_cost = gear_cost or {}
        self._min_step = min_step  # Delay before attempting to get gear
        self._max_step = max_step  # Stop trying after this step (0 = no limit)
        self._bb_attempts_key = f"{goal_name}_total_attempts"
        self._bb_giveup_step_key = f"{goal_name}_giveup_step"
        self._bb_bump_count_key = f"{goal_name}_bump_count"
        self._bb_last_dist_key = f"{goal_name}_last_dist"

    # Minimum team resource reserve — don't consume below this level
    RESOURCE_RESERVE = 1

    def _team_can_afford(self, ctx: SlankyContext) -> bool:
        """Check if the team can afford gear while maintaining reserves."""
        if not self._gear_cost:
            return True
        s = ctx.state
        team_inv = {
            "carbon": s.team_carbon,
            "oxygen": s.team_oxygen,
            "germanium": s.team_germanium,
            "silicon": s.team_silicon,
        }
        # Must have cost + reserve for each resource
        return all(
            team_inv.get(res, 0) >= amt + self.RESOURCE_RESERVE
            for res, amt in self._gear_cost.items()
        )

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Satisfied if we have the gear
        if getattr(ctx.state, self._gear_attr, False):
            # Got gear - reset attempts for next time
            ctx.blackboard[self._bb_attempts_key] = 0
            ctx.blackboard[self._bb_bump_count_key] = 0
            return True
        # Skip if too early (let miners get gear first)
        if self._min_step > 0 and ctx.step < self._min_step:
            if ctx.trace:
                ctx.trace.skip(self.name, f"waiting until step {self._min_step}")
            return True
        # Skip if phase is over (used for temporary gear like early mining).
        # Gears are MUTUALLY EXCLUSIVE — acquiring one replaces the other.
        # Re-acquiring past max_step would create a cycling loop with later gear goals.
        if self._max_step > 0 and ctx.step >= self._max_step:
            return True  # Phase over — skip permanently
        # Also "satisfied" (skip) if we gave up recently
        giveup_step = ctx.blackboard.get(self._bb_giveup_step_key, -9999)
        if ctx.step - giveup_step < self.RETRY_INTERVAL:
            return True
        # Pre-positioning: navigate to station before resources arrive so gear
        # is acquired instantly when miners produce.
        # BUT: if team has 0 total resources after step 20, no miner is producing
        # (small sub-team) — skip and let agent mine instead of waiting forever.
        if not self._team_can_afford(ctx):
            s = ctx.state
            team_total = (
                s.team_carbon + s.team_oxygen + s.team_germanium + s.team_silicon
            )
            if ctx.step > 20 and team_total == 0:
                # No resources after 20 steps = no miner producing. Go mine.
                if ctx.trace:
                    ctx.trace.skip(
                        self.name, "no resources after step 20, mining instead"
                    )
                return True
            if ctx.step > 100:
                # Late game: skip if team can't afford
                if ctx.trace:
                    ctx.trace.skip(self.name, "team lacks resources")
                return True
        return False

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        can_afford = self._team_can_afford(ctx)

        # Only count attempts when team CAN afford — don't penalize waiting for resources
        if can_afford:
            attempts = ctx.blackboard.get(self._bb_attempts_key, 0) + 1
            ctx.blackboard[self._bb_attempts_key] = attempts

            if attempts > self.MAX_TOTAL_ATTEMPTS:
                # Give up - station unreachable or stuck
                ctx.blackboard[self._bb_giveup_step_key] = ctx.step
                ctx.blackboard[self._bb_attempts_key] = 0
                ctx.blackboard[self._bb_bump_count_key] = 0
                if ctx.trace:
                    ctx.trace.activate(self.name, "giving up after max attempts")
                return None  # Skip to next goal

        # Find station by type (filter to own team if known)
        pf = ctx.team_property_filter()
        result = ctx.map.find_nearest(
            ctx.state.position, type_contains=self._station_type, property_filter=pf
        )
        if result is None:
            # Station not discovered yet — navigate toward hub area
            from cogas_agents.policy.scripted_agent.slanky.policy import SPAWN_POS  # noqa: PLC0415

            station_area = (SPAWN_POS[0] + 5, SPAWN_POS[1])
            area_dist = _manhattan(ctx.state.position, station_area)
            if ctx.trace:
                ctx.trace.activate(
                    self.name,
                    f"exploring for {self._station_type} (hub area dist={area_dist})",
                )
            if area_dist > 2:
                return ctx.navigator.get_action(
                    ctx.state.position, station_area, ctx.map, reach_adjacent=True
                )
            return ctx.navigator.explore(ctx.state.position, ctx.map)

        station_pos, _ = result
        dist = _manhattan(ctx.state.position, station_pos)

        if ctx.trace:
            ctx.trace.nav_target = station_pos

        # Track if we're making progress toward the station
        last_dist = ctx.blackboard.get(self._bb_last_dist_key, 999)
        ctx.blackboard[self._bb_last_dist_key] = dist

        if dist <= 1:
            if not can_afford:
                # Pre-positioned at station, waiting for resources — bump anyway
                # (station won't give gear but agent stays positioned)
                if ctx.trace:
                    ctx.trace.activate(self.name, "waiting at station for resources")
                return _move_toward(ctx.state.position, station_pos)

            # Adjacent to station and can afford — try to bump into it
            bump_count = ctx.blackboard.get(self._bb_bump_count_key, 0) + 1
            ctx.blackboard[self._bb_bump_count_key] = bump_count

            if bump_count > self.MAX_BUMPS_AT_STATION:
                # Stuck at dist=1 - explore to find another path
                ctx.blackboard[self._bb_bump_count_key] = 0
                if ctx.trace:
                    ctx.trace.activate(self.name, "stuck at dist=1, exploring")
                ctx.navigator._cached_path = None
                ctx.navigator._cached_target = None
                return ctx.navigator.explore(ctx.state.position, ctx.map)

            action = _move_toward(ctx.state.position, station_pos)
            if ctx.trace:
                ctx.trace.activate(
                    self.name,
                    f"bump {bump_count}/{self.MAX_BUMPS_AT_STATION} "
                    f"pos={ctx.state.position} station={station_pos} → {action.name}",
                )
            return action

        # Not adjacent yet - navigate toward station
        ctx.blackboard[self._bb_bump_count_key] = 0

        # If we're not making progress (dist not decreasing), clear cache and try fresh path
        attempts = ctx.blackboard.get(self._bb_attempts_key, 0)
        if dist >= last_dist and attempts > 10:
            ctx.navigator._cached_path = None
            ctx.navigator._cached_target = None

        return ctx.navigator.get_action(
            ctx.state.position, station_pos, ctx.map, reach_adjacent=True
        )
