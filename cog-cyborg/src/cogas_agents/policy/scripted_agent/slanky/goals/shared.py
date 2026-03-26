"""Shared goals used by multiple roles."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from cogas_agents.policy.scripted_agent.slanky.navigator import _manhattan, _move_toward
from mettagrid.simulator import Action

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext


class GetHeartsGoal(Goal):
    """Navigate to hub to acquire hearts.

    Hearts cost 7 of each element from the team. Skip if the
    team can't afford it to avoid wasting time at the hub.
    The agent bumps the hub to deposit minerals and get/make a heart.

    Tracks bump attempts to avoid getting stuck at the hub when hearts
    can't actually be made (e.g., multiple agents competing for resources).
    """

    name = "GetHearts"
    # Cost per heart: 7 of each element
    HEART_COST = {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}
    MAX_BUMPS = 5  # Give up after this many bumps without getting a heart
    COOLDOWN_STEPS = 30

    def __init__(
        self,
        min_hearts: int = 1,
        early_urgency_until: int = 0,
        allow_without_gear: bool = False,
        early_free_until: int = 0,
        early_min_hearts: int = 0,
        early_min_hearts_until: int = 0,
        late_min_hearts: int = 0,
        late_min_hearts_from: int = 0,
    ) -> None:
        self._min_hearts = min_hearts
        self._early_urgency_until = early_urgency_until
        self._allow_without_gear = allow_without_gear
        self._early_free_until = early_free_until  # Skip afford check before this step (hub has free initial hearts)
        self._early_min_hearts = (
            early_min_hearts  # Lower batch target before early_min_hearts_until
        )
        self._early_min_hearts_until = early_min_hearts_until
        self._late_min_hearts = late_min_hearts
        self._late_min_hearts_from = late_min_hearts_from

    # Minimum team resource reserve — don't consume below this level
    RESOURCE_RESERVE = 1

    def _effective_min_hearts(self, step: int) -> int:
        """Return batch size: lower early (parallel captures), full later (efficient trips)."""
        if self._early_min_hearts > 0 and step < self._early_min_hearts_until:
            return self._early_min_hearts
        if self._late_min_hearts > 0 and step >= self._late_min_hearts_from:
            return self._late_min_hearts
        return self._min_hearts

    def _team_can_afford_heart(self, ctx: SlankyContext) -> bool:
        s = ctx.state
        # During early game, drop reserve to 0 for more aggressive heart acquisition
        r = (
            0
            if (self._early_urgency_until > 0 and ctx.step < self._early_urgency_until)
            else self.RESOURCE_RESERVE
        )
        # Game charges 7 of each element per heart (config.py HEART_COST)
        return (
            s.team_carbon >= 7 + r
            and s.team_oxygen >= 7 + r
            and s.team_germanium >= 7 + r
            and s.team_silicon >= 7 + r
        )

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Fully stocked — done refilling
        effective_min = self._effective_min_hearts(ctx.step)
        if ctx.state.heart >= effective_min:
            ctx.blackboard["_heart_refilling"] = False
            ctx.blackboard.pop("_heart_bumps", None)
            ctx.blackboard.pop("_heart_cooldown_until", None)
            return True

        # Have hearts but not at target: if not actively refilling, let alignment use them
        if ctx.state.heart > 0 and not ctx.blackboard.get("_heart_refilling", False):
            return True  # Skip — AlignJunctionGoal will consume these hearts

        # No hearts OR actively refilling to batch size — enter/stay in refill mode
        ctx.blackboard["_heart_refilling"] = True

        # Skip if agent has no gear to use hearts (aligner or scrambler)
        # allow_without_gear: get hearts pre-gear (saves hub return trip at game start)
        if not self._allow_without_gear:
            if not ctx.state.aligner_gear and not getattr(
                ctx.state, "scrambler_gear", False
            ):
                if ctx.trace:
                    ctx.trace.skip(self.name, "no gear to use hearts")
                return True
        # Skip if team can't afford a heart (mine instead, come back later).
        # Exception: early game when hub has free initial hearts (pre-funded).
        # Gear costs may have depleted team resources, but free hearts exist.
        if not self._team_can_afford_heart(ctx):
            if self._early_free_until > 0 and ctx.step < self._early_free_until:
                pass  # Try anyway — hub may have free initial hearts
            else:
                if ctx.trace:
                    ctx.trace.skip(self.name, "team lacks resources for heart")
                return True
        # Skip if on cooldown after too many failed bumps
        cooldown_until = ctx.blackboard.get("_heart_cooldown_until", 0)
        if ctx.step < cooldown_until:
            if ctx.trace:
                ctx.trace.skip(self.name, f"cooldown until step {cooldown_until}")
            return True
        return False

    def execute(self, ctx: SlankyContext) -> Action:
        # Find own team's hub (primary source of hearts)
        pf = ctx.team_property_filter()
        result = ctx.map.find_nearest(
            ctx.state.position, type_contains="hub", property_filter=pf
        )
        if result is None:
            # Hub not discovered yet — navigate toward hub area
            from cogas_agents.policy.scripted_agent.slanky.policy import SPAWN_POS  # noqa: PLC0415

            station_area = (SPAWN_POS[0] + 5, SPAWN_POS[1])
            area_dist = _manhattan(ctx.state.position, station_area)
            if area_dist > 2:
                return ctx.navigator.get_action(
                    ctx.state.position, station_area, ctx.map, reach_adjacent=True
                )
            return ctx.navigator.explore(ctx.state.position, ctx.map)

        hub_pos, _ = result
        if ctx.trace:
            ctx.trace.nav_target = hub_pos

        dist = _manhattan(ctx.state.position, hub_pos)
        if dist <= 1:
            # Reset bump counter when a heart was received (detect heart increase)
            prev_heart = ctx.blackboard.get("_heart_bump_prev", ctx.state.heart)
            if ctx.state.heart > prev_heart:
                ctx.blackboard["_heart_bumps"] = 0
            ctx.blackboard["_heart_bump_prev"] = ctx.state.heart

            bumps = ctx.blackboard.get("_heart_bumps", 0) + 1
            ctx.blackboard["_heart_bumps"] = bumps

            if bumps > self.MAX_BUMPS:
                # Too many bumps without getting a heart — enter cooldown
                ctx.blackboard["_heart_cooldown_until"] = ctx.step + self.COOLDOWN_STEPS
                ctx.blackboard["_heart_bumps"] = 0
                if ctx.trace:
                    ctx.trace.activate(
                        self.name, f"giving up after {bumps} bumps, mining instead"
                    )
                return ctx.navigator.explore(
                    ctx.state.position,
                    ctx.map,
                    direction_bias=["north", "east", "south", "west"][ctx.agent_id % 4],
                )

            # Bump the hub — deposits minerals (if cargo) or gets/makes heart (if empty)
            return _move_toward(ctx.state.position, hub_pos)
        # Moving toward hub — reset bump counter and prev heart tracker
        ctx.blackboard["_heart_bumps"] = 0
        ctx.blackboard.pop("_heart_bump_prev", None)
        return ctx.navigator.get_action(
            ctx.state.position, hub_pos, ctx.map, reach_adjacent=True
        )


class EmergencyMineGoal(Goal):
    """Emergency mining: all cogs mine when any resource is critically low.

    Activates when any resource < CRITICAL_LOW and agent has no hearts.
    Stays active until all resources > RECOVERY_THRESHOLD.
    Agents with hearts should use them (hearts are valuable), so they skip this.
    """

    name = "EmergencyMine"
    CRITICAL_LOW = 5
    RECOVERY_THRESHOLD = 12

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Agents with hearts should use them, not mine
        if ctx.state.heart > 0:
            if ctx.trace:
                ctx.trace.skip(self.name, f"has {ctx.state.heart} hearts")
            return True

        # Let real miners take affordable miner gear first so emergency mining
        # starts with the 10x tool instead of locking the opening into 1x loops.
        if ctx.role == "miner" and not ctx.state.miner_gear:
            from .miner import MINER_GEAR_COST  # noqa: PLC0415

            team_inv = {
                "carbon": ctx.state.team_carbon,
                "oxygen": ctx.state.team_oxygen,
                "germanium": ctx.state.team_germanium,
                "silicon": ctx.state.team_silicon,
            }
            if all(team_inv.get(res, 0) >= amt for res, amt in MINER_GEAR_COST.items()):
                if ctx.trace:
                    ctx.trace.skip(self.name, "miner can afford gear")
                return True

        s = ctx.state
        resources = [s.team_carbon, s.team_oxygen, s.team_germanium, s.team_silicon]
        min_resource = min(resources)

        # Check if we're in emergency mode (tracked in blackboard)
        in_emergency = ctx.blackboard.get("_emergency_mine_active", False)

        if in_emergency:
            # Stay in emergency until all resources > RECOVERY_THRESHOLD
            if all(r > self.RECOVERY_THRESHOLD for r in resources):
                ctx.blackboard["_emergency_mine_active"] = False
                if ctx.trace:
                    ctx.trace.skip(
                        self.name,
                        f"recovered, all resources > {self.RECOVERY_THRESHOLD}",
                    )
                return True
            # Still in emergency
            return False
        else:
            # Enter emergency if any resource < CRITICAL_LOW
            if min_resource < self.CRITICAL_LOW:
                ctx.blackboard["_emergency_mine_active"] = True
                return False
            return True

    def execute(self, ctx: SlankyContext) -> Action:
        from .miner import RESOURCE_TYPES, _extractor_recently_failed  # noqa: PLC0415

        s = ctx.state
        team_inv = {
            "carbon": s.team_carbon,
            "oxygen": s.team_oxygen,
            "germanium": s.team_germanium,
            "silicon": s.team_silicon,
        }

        # Find the lowest resource
        lowest_resource = min(RESOURCE_TYPES, key=lambda r: team_inv[r])

        if ctx.trace:
            ctx.trace.activate(
                self.name, f"EMERGENCY: {lowest_resource}={team_inv[lowest_resource]}"
            )

        # MINE FIRST: Check if adjacent to an extractor with cargo capacity
        if ctx.state.cargo_total < ctx.state.cargo_capacity:
            for pos, e in ctx.map.find(type=f"{lowest_resource}_extractor"):
                if e.properties.get("remaining_uses", 999) <= 0:
                    continue
                if e.properties.get("inventory_amount", -1) == 0:
                    continue
                if _extractor_recently_failed(ctx, pos):
                    continue
                if _manhattan(ctx.state.position, pos) <= 1:
                    return _move_toward(ctx.state.position, pos)

            # Also check any other extractor type if adjacent
            for resource in RESOURCE_TYPES:
                if resource == lowest_resource:
                    continue
                for pos, e in ctx.map.find(type=f"{resource}_extractor"):
                    if e.properties.get("remaining_uses", 999) <= 0:
                        continue
                    if e.properties.get("inventory_amount", -1) == 0:
                        continue
                    if _extractor_recently_failed(ctx, pos):
                        continue
                    if _manhattan(ctx.state.position, pos) <= 1:
                        return _move_toward(ctx.state.position, pos)

        # DEPOSIT SECOND: If carrying resources and not adjacent to extractor
        if ctx.state.cargo_total > 0:
            depot_pos = _find_deposit(ctx)
            if depot_pos is not None:
                if ctx.trace:
                    ctx.trace.nav_target = depot_pos
                dist = _manhattan(ctx.state.position, depot_pos)
                if dist <= 1:
                    return _move_toward(ctx.state.position, depot_pos)
                return ctx.navigator.get_action(
                    ctx.state.position, depot_pos, ctx.map, reach_adjacent=True
                )

        # Find extractor for the lowest resource
        target_pos: tuple[int, int] | None = None
        best_dist = 9999
        for pos, e in ctx.map.find(type=f"{lowest_resource}_extractor"):
            if e.properties.get("remaining_uses", 999) <= 0:
                continue
            if e.properties.get("inventory_amount", -1) == 0:
                continue
            if _extractor_recently_failed(ctx, pos):
                continue
            d = _manhattan(ctx.state.position, pos)
            if d < best_dist:
                best_dist = d
                target_pos = pos

        # If no extractor for lowest resource, try any extractor
        if target_pos is None:
            for resource in RESOURCE_TYPES:
                for pos, e in ctx.map.find(type=f"{resource}_extractor"):
                    if e.properties.get("remaining_uses", 999) <= 0:
                        continue
                    if e.properties.get("inventory_amount", -1) == 0:
                        continue
                    if _extractor_recently_failed(ctx, pos):
                        continue
                    d = _manhattan(ctx.state.position, pos)
                    if d < best_dist:
                        best_dist = d
                        target_pos = pos

        if target_pos is not None:
            if ctx.trace:
                ctx.trace.nav_target = target_pos
            if best_dist <= 1:
                return _move_toward(ctx.state.position, target_pos)
            return ctx.navigator.get_action(
                ctx.state.position, target_pos, ctx.map, reach_adjacent=True
            )

        # No extractors known — explore
        return ctx.navigator.explore(
            ctx.state.position,
            ctx.map,
            direction_bias=["north", "east", "south", "west"][ctx.agent_id % 4],
        )


class FallbackMineGoal(Goal):
    """Fallback: mine resources when combat roles can't act.

    Used at the bottom of aligner/scrambler goal lists so they contribute
    to the economy instead of idling when they lack gear or hearts.

    Tracks cargo to keep bumping extractor while cargo increases, only
    depositing when cargo stops increasing (extractor depleted) or full.
    """

    name = "FallbackMine"
    STALL_THRESHOLD = 5  # How many ticks with no cargo increase before depositing

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        from .miner import _team_resources_sufficient  # noqa: PLC0415

        # Stop fallback mining when team is well-stocked
        if _team_resources_sufficient(ctx) and ctx.state.cargo_total == 0:
            return True
        return False

    def execute(self, ctx: SlankyContext) -> Action:
        from .miner import RESOURCE_TYPES, _extractor_recently_failed  # noqa: PLC0415

        cargo = ctx.state.cargo_total
        prev_cargo = ctx.blackboard.get("_fb_last_cargo", 0)
        ctx.blackboard["_fb_last_cargo"] = cargo

        # Find nearest usable extractor (any resource type)
        best: tuple[int, tuple[int, int]] | None = None
        for resource in RESOURCE_TYPES:
            for pos, e in ctx.map.find(type=f"{resource}_extractor"):
                if e.properties.get("remaining_uses", 999) <= 0:
                    continue
                if e.properties.get("inventory_amount", -1) == 0:
                    continue
                if _extractor_recently_failed(ctx, pos):
                    continue
                d = _manhattan(ctx.state.position, pos)
                if best is None or d < best[0]:
                    best = (d, pos)

        # Check if adjacent to an extractor
        at_extractor = best is not None and best[0] <= 1

        # If at extractor and cargo is increasing, keep mining!
        if at_extractor and cargo < ctx.state.cargo_capacity:
            if cargo > prev_cargo:
                # Cargo increased, reset stall counter and keep mining
                ctx.blackboard["_fb_stall_count"] = 0
                return _move_toward(ctx.state.position, best[1])
            else:
                # Cargo not increasing, track stalls
                stall_count = ctx.blackboard.get("_fb_stall_count", 0) + 1
                ctx.blackboard["_fb_stall_count"] = stall_count

                if stall_count < self.STALL_THRESHOLD:
                    # Still within threshold, keep trying
                    return _move_toward(ctx.state.position, best[1])
                # Stall threshold reached, go deposit

        # If carrying resources and (cargo full OR extractor depleted), deposit
        if cargo > 0:
            # Check if cargo is full or we've stalled at extractor
            should_deposit = cargo >= ctx.state.cargo_capacity
            if at_extractor:
                stall_count = ctx.blackboard.get("_fb_stall_count", 0)
                should_deposit = should_deposit or stall_count >= self.STALL_THRESHOLD

            if should_deposit:
                depot_pos = _find_deposit(ctx)
                if depot_pos is not None:
                    if ctx.trace:
                        ctx.trace.nav_target = depot_pos
                    dist = _manhattan(ctx.state.position, depot_pos)
                    if dist <= 1:
                        ctx.blackboard["_fb_stall_count"] = 0  # Reset on deposit
                        return _move_toward(ctx.state.position, depot_pos)
                    return ctx.navigator.get_action(
                        ctx.state.position, depot_pos, ctx.map, reach_adjacent=True
                    )

        # Navigate to extractor
        if best is not None:
            if ctx.trace:
                ctx.trace.nav_target = best[1]
            dist = best[0]
            if dist <= 1:
                return _move_toward(ctx.state.position, best[1])
            return ctx.navigator.get_action(
                ctx.state.position, best[1], ctx.map, reach_adjacent=True
            )

        # No extractors known — explore
        return ctx.navigator.explore(
            ctx.state.position,
            ctx.map,
            direction_bias=["north", "east", "south", "west"][ctx.agent_id % 4],
        )


def _find_deposit(ctx: "SlankyContext") -> tuple[int, int] | None:
    """Find nearest hub or junction for depositing resources."""
    pos = ctx.state.position
    hub_filter = ctx.team_property_filter()
    candidates: list[tuple[int, tuple[int, int]]] = []
    for apos, _ in ctx.map.find(type_contains="hub", property_filter=hub_filter):
        candidates.append((_manhattan(pos, apos), apos))
    for jpos, _ in ctx.map.find(
        type_contains="junction", property_filter={"alignment": ctx.my_alignment}
    ):
        candidates.append((_manhattan(pos, jpos), jpos))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]
