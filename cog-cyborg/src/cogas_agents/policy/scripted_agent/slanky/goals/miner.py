"""Miner goals — pick resource, mine, deposit."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from cogas_agents.policy.scripted_agent.slanky.navigator import _manhattan, _move_toward
from mettagrid.simulator import Action

from .gear import GetGearGoal

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext


MINER_GEAR_COST = {"carbon": 1, "oxygen": 1, "germanium": 3, "silicon": 1}


class GetMinerGearGoal(GetGearGoal):
    """Get miner gear (decoder, costs C=1 from team assembler).

    Miners always get gear regardless of reserves — they produce resources.
    In mettagrid 0.16.5, decoder costs just carbon:1 at the assembler.
    """

    def __init__(self, max_step: int = 0) -> None:
        super().__init__(
            gear_attr="miner_gear",
            station_type="miner",
            goal_name="GetMinerGear",
            gear_cost=MINER_GEAR_COST,
            max_step=max_step,
        )

    def _team_can_afford(self, ctx: "SlankyContext") -> bool:
        """Miners always get gear if affordable — 10x cargo capacity is worth it.

        Even if team is well-stocked, get gear to mine more efficiently.
        """
        if not self._gear_cost:
            return True
        s = ctx.state
        team_inv = {
            "carbon": s.team_carbon,
            "oxygen": s.team_oxygen,
            "germanium": s.team_germanium,
            "silicon": s.team_silicon,
        }
        # No reserve requirement for miners — just need the cost
        return all(team_inv.get(res, 0) >= amt for res, amt in self._gear_cost.items())


# Resource types that can be mined
RESOURCE_TYPES = ["carbon", "oxygen", "germanium", "silicon"]


def _get_adaptive_threshold(step: int) -> int:
    """Get adaptive team sufficient threshold based on game phase.

    Keep mining aggressively — more resources = more hearts = more aligner actions.
    High threshold ensures miners stay productive throughout the game.
    """
    return 9999  # Never idle — always mine to feed aligners hearts


def _team_resources_sufficient(ctx: "SlankyContext") -> bool:
    """Return True when team has enough of every resource (threshold adapts to game phase)."""
    threshold = _get_adaptive_threshold(ctx.step)
    s = ctx.state
    return (
        s.team_carbon > threshold
        and s.team_oxygen > threshold
        and s.team_germanium > threshold
        and s.team_silicon > threshold
    )


class ExploreHubGoal(Goal):
    """Explore the hub to discover all 4 extractors before mining.

    Extractors are at hub corners: (±5, ±5) from center.
    Each miner visits corners in a rotated order based on agent_id.
    """

    name = "ExploreHub"
    # Hub corner offsets from SPAWN_POS — extractors at these positions
    HUB_OFFSETS = [(-5, -5), (-5, 5), (5, 5), (5, -5)]

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        found = sum(1 for r in RESOURCE_TYPES if ctx.map.find(type=f"{r}_extractor"))
        if found >= 4:
            return True
        # Time limit: don't explore forever
        if ctx.step > 15:
            return True
        return False

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        from cogas_agents.policy.scripted_agent.slanky.policy import SPAWN_POS  # noqa: PLC0415

        corner_idx = ctx.blackboard.get("_hub_corner_idx", ctx.agent_id % 4)
        offsets = self.HUB_OFFSETS
        target = (
            SPAWN_POS[0] + offsets[corner_idx][0],
            SPAWN_POS[1] + offsets[corner_idx][1],
        )

        dist = _manhattan(ctx.state.position, target)
        if dist <= 2:
            corner_idx = (corner_idx + 1) % 4
            ctx.blackboard["_hub_corner_idx"] = corner_idx
            target = (
                SPAWN_POS[0] + offsets[corner_idx][0],
                SPAWN_POS[1] + offsets[corner_idx][1],
            )

        if ctx.trace:
            ctx.trace.nav_target = target
            found = sum(
                1 for r in RESOURCE_TYPES if ctx.map.find(type=f"{r}_extractor")
            )
            ctx.trace.activate(self.name, f"corner={corner_idx} found={found}/4")

        return ctx.navigator.get_action(
            ctx.state.position, target, ctx.map, reach_adjacent=True
        )


class PickResourceGoal(Goal):
    """Select a target resource based on team needs.

    Priority order:
    1. Resources below threshold — mine the lowest
    2. If all above threshold, pick the one we have least of (for balance)

    Bottleneck switching: If current target is >20% above mean and any element
    is <10% below mean, switch to the bottleneck element to keep resources balanced.
    Re-evaluates every 50 steps, or immediately if a resource is critically low.
    """

    name = "PickResource"
    REEVALUATE_INTERVAL = 50
    CRITICAL_THRESHOLD = 20  # Force re-evaluation if any resource below this
    ABOVE_MEAN_THRESHOLD = 0.20  # Switch if target is 20% above mean
    BELOW_MEAN_THRESHOLD = 0.10  # Switch if bottleneck is 10% below mean
    MIN_MEAN_FOR_BOTTLENECK = 30  # Don't do bottleneck switching if mean < this

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Don't bother picking a resource if team is well-stocked
        if _team_resources_sufficient(ctx):
            return True

        if "target_resource" not in ctx.blackboard:
            return False

        current_target = ctx.blackboard.get("target_resource")

        # Get team resource levels
        team_inv = {
            "carbon": ctx.state.team_carbon,
            "oxygen": ctx.state.team_oxygen,
            "germanium": ctx.state.team_germanium,
            "silicon": ctx.state.team_silicon,
        }

        # Force re-evaluation if any resource is critically low and we're not targeting it
        critically_low = [
            res for res, amt in team_inv.items() if amt < self.CRITICAL_THRESHOLD
        ]
        if critically_low and current_target not in critically_low:
            lowest = min(critically_low, key=lambda r: team_inv[r])
            if ctx.trace:
                ctx.trace.skip(
                    self.name,
                    f"critical: {lowest}={team_inv[lowest]}, switching from {current_target}",
                )
            ctx.blackboard.pop("target_resource", None)
            return False

        # Bottleneck switching: if target is >20% above mean and any element is <10% below mean
        # Only do this if mean >= MIN_MEAN_FOR_BOTTLENECK (avoid early game thrashing)
        mean_count = sum(team_inv.values()) / len(team_inv)
        if mean_count >= self.MIN_MEAN_FOR_BOTTLENECK:
            target_amount = team_inv.get(current_target, 0)
            above_mean_limit = mean_count * (1 + self.ABOVE_MEAN_THRESHOLD)
            below_mean_limit = mean_count * (1 - self.BELOW_MEAN_THRESHOLD)

            if target_amount > above_mean_limit:
                # Find bottleneck elements (below 10% of mean)
                bottlenecks = [
                    res for res, amt in team_inv.items() if amt < below_mean_limit
                ]
                if bottlenecks:
                    # Switch to the lowest bottleneck
                    lowest_bottleneck = min(bottlenecks, key=lambda r: team_inv[r])
                    if ctx.trace:
                        ctx.trace.skip(
                            self.name,
                            f"bottleneck: {current_target}={target_amount} "
                            f">{above_mean_limit:.0f} (mean={mean_count:.0f}), "
                            f"switching to {lowest_bottleneck}={team_inv[lowest_bottleneck]} "
                            f"<{below_mean_limit:.0f}",
                        )
                    # Set the bottleneck as explicit target so execute() uses it even without extractor
                    ctx.blackboard["_bottleneck_target"] = lowest_bottleneck
                    ctx.blackboard.pop("target_resource", None)
                    return False

        # Re-evaluate periodically to ensure we're mining what's needed
        last_pick = ctx.blackboard.get("_target_resource_step", 0)
        if ctx.step - last_pick >= self.REEVALUATE_INTERVAL:
            ctx.blackboard.pop("target_resource", None)
            return False

        return True

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        # Get team resource levels
        team_inv = {
            "carbon": ctx.state.team_carbon,
            "oxygen": ctx.state.team_oxygen,
            "germanium": ctx.state.team_germanium,
            "silicon": ctx.state.team_silicon,
        }

        # Check if we have a bottleneck target from is_satisfied (use it even if no extractor known)
        bottleneck_target = ctx.blackboard.pop("_bottleneck_target", None)
        if bottleneck_target:
            ctx.blackboard["target_resource"] = bottleneck_target
            ctx.blackboard["_target_resource_step"] = ctx.step
            if ctx.trace:
                ctx.trace.activate(
                    self.name,
                    f"bottleneck={bottleneck_target} (will explore if no extractor) team={team_inv}",
                )
            # Return None to let MineResource run in the same tick
            return None

        # Find resources with available extractors (prefer uncrowded)
        available_resources: list[tuple[int, str]] = []
        for resource in RESOURCE_TYPES:
            extractors = ctx.map.find(type=f"{resource}_extractor")
            usable = [
                (pos, e)
                for pos, e in extractors
                if e.properties.get("remaining_uses", 999) > 0
                and e.properties.get("inventory_amount", -1) != 0
                and not _extractor_recently_failed(ctx, pos)
                and not _extractor_crowded(ctx, pos)
            ]
            if not usable:
                # All crowded — still count as available but deprioritize
                usable = [
                    (pos, e)
                    for pos, e in extractors
                    if e.properties.get("remaining_uses", 999) > 0
                    and e.properties.get("inventory_amount", -1) != 0
                    and not _extractor_recently_failed(ctx, pos)
                ]
            if usable:
                amount = team_inv.get(resource, 0)
                available_resources.append((amount, resource))

        if not available_resources:
            # No extractors known — pick carbon as default, MineResource will explore
            ctx.blackboard["target_resource"] = "carbon"
            ctx.blackboard["_target_resource_step"] = ctx.step
            if ctx.trace:
                ctx.trace.activate(
                    self.name, "no extractors known, defaulting to carbon"
                )
            # Return None to let MineResource explore in the same tick
            return None

        # Priority: resources below threshold first (sorted by amount), then others
        threshold = _get_adaptive_threshold(ctx.step)
        below_threshold = [
            (amt, res) for amt, res in available_resources if amt < threshold
        ]
        if below_threshold:
            # Mine the resource we have least of that's below threshold
            below_threshold.sort()
            best_resource = below_threshold[0][1]
            if ctx.trace:
                ctx.trace.activate(
                    self.name,
                    f"need={best_resource} (below {threshold}) team={team_inv}",
                )
        else:
            # All above threshold — pick the one with least (for balance)
            available_resources.sort()
            best_resource = available_resources[0][1]
            if ctx.trace:
                ctx.trace.activate(
                    self.name,
                    f"need={best_resource} (all above {threshold}) team={team_inv}",
                )

        ctx.blackboard["target_resource"] = best_resource
        ctx.blackboard["_target_resource_step"] = ctx.step
        # Return None to let MineResource run in the same tick
        return None


def _extractor_recently_failed(ctx: SlankyContext, pos: tuple[int, int]) -> bool:
    """Check if we recently failed to mine from this extractor."""
    failed_step = ctx.blackboard.get(f"mine_failed_{pos}", -9999)
    return ctx.step - failed_step < 30  # Short cooldown — come back after depositing


def _extractor_crowded(
    ctx: SlankyContext, pos: tuple[int, int], max_agents: int = 2
) -> bool:
    """Check if an extractor has too many agents nearby (dinky-style crowding avoidance).

    Skip extractors with more than max_agents within 2 cells to reduce contention.
    Uses type index for O(agents) instead of O(all_entities) scan.
    """
    count = 0
    agent_positions = ctx.map._type_index.get("agent", set())
    for apos in agent_positions:
        if _manhattan(apos, pos) <= 2:
            count += 1
            if count > max_agents:
                return True
    return False


class DepositCargoGoal(Goal):
    """Deposit resources at nearest cogs-aligned building when cargo is full or extractor depleted.

    Triggers when:
    1. Cargo reaches deposit_pct% of capacity (default 100% = full), OR
    2. At extractor and cargo stopped increasing (extractor depleted)

    Once triggered, keeps depositing until cargo is EMPTY.
    Tracks attempts and marks depots as failed if cargo doesn't decrease.
    """

    name = "DepositCargo"
    MAX_ATTEMPTS_PER_DEPOT = 5
    STALL_THRESHOLD = (
        3  # How many ticks at extractor with no cargo increase before depositing
    )

    def __init__(self, deposit_pct: int = 100) -> None:
        self._deposit_pct = deposit_pct  # 100 = full, 50 = half capacity

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        cargo = ctx.state.cargo_total

        # If we're currently depositing (flag set), keep going until empty
        if ctx.blackboard.get("_depositing", False):
            if cargo == 0:
                ctx.blackboard["_depositing"] = False
                # Clear extractor tracking
                ctx.blackboard.pop("_at_extractor_stall_count", None)
                return True
            return False  # Keep depositing until empty

        # Not currently depositing - check if we should start
        capacity = ctx.state.cargo_capacity
        threshold = max(1, capacity * self._deposit_pct // 100)

        # Trigger 1: Cargo reaches threshold
        if cargo >= threshold:
            ctx.blackboard["_depositing"] = True
            return False  # Start depositing

        # Trigger 2: At extractor and cargo stopped increasing (extractor depleted)
        if cargo > 0:
            prev_cargo = ctx.blackboard.get("_deposit_check_cargo", 0)
            ctx.blackboard["_deposit_check_cargo"] = cargo

            # Check if adjacent to an extractor
            at_extractor = self._adjacent_to_extractor(ctx)

            if at_extractor:
                if cargo <= prev_cargo:
                    # Cargo not increasing at extractor
                    stall_count = ctx.blackboard.get("_at_extractor_stall_count", 0) + 1
                    ctx.blackboard["_at_extractor_stall_count"] = stall_count

                    if stall_count >= self.STALL_THRESHOLD:
                        # Extractor depleted, go deposit what we have
                        ctx.blackboard["_depositing"] = True
                        ctx.blackboard["_at_extractor_stall_count"] = 0
                        if ctx.trace:
                            ctx.trace.activate(
                                self.name, f"extractor depleted, depositing {cargo}"
                            )
                        return False
                else:
                    # Cargo increased, reset stall counter
                    ctx.blackboard["_at_extractor_stall_count"] = 0
            else:
                # Not at extractor, reset stall counter
                ctx.blackboard["_at_extractor_stall_count"] = 0

        return True  # Don't need to deposit yet

    def _adjacent_to_extractor(self, ctx: SlankyContext) -> bool:
        """Check if agent is adjacent to any extractor."""
        pos = ctx.state.position
        for resource in RESOURCE_TYPES:
            for epos, _ in ctx.map.find(type=f"{resource}_extractor"):
                if _manhattan(pos, epos) <= 1:
                    return True
        return False

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        # Track cargo to detect successful deposit
        prev_cargo = ctx.blackboard.get("prev_deposit_cargo", ctx.state.cargo_total)
        current_cargo = ctx.state.cargo_total
        ctx.blackboard["prev_deposit_cargo"] = current_cargo

        # Find nearest cogs depot
        depot_pos = _find_cogs_depot(ctx)
        if depot_pos is None:
            return ctx.navigator.explore(ctx.state.position, ctx.map)

        if ctx.trace:
            ctx.trace.nav_target = depot_pos

        dist = _manhattan(ctx.state.position, depot_pos)
        if dist <= 1:
            # Adjacent to depot - track attempts
            attempts_key = f"deposit_attempts_{depot_pos}"
            attempts = ctx.blackboard.get(attempts_key, 0) + 1

            # Reset if cargo decreased (deposit succeeded)
            if current_cargo < prev_cargo:
                ctx.blackboard[attempts_key] = 0
            else:
                ctx.blackboard[attempts_key] = attempts

                if attempts > self.MAX_ATTEMPTS_PER_DEPOT:
                    # Mark as failed temporarily
                    ctx.blackboard[f"deposit_failed_{depot_pos}"] = ctx.step
                    ctx.blackboard[attempts_key] = 0
                    if ctx.trace:
                        ctx.trace.activate(self.name, f"giving up on {depot_pos}")
                    return ctx.navigator.explore(ctx.state.position, ctx.map)

            return _move_toward(ctx.state.position, depot_pos)

        # Not adjacent - reset attempts
        ctx.blackboard[f"deposit_attempts_{depot_pos}"] = 0
        return ctx.navigator.get_action(
            ctx.state.position, depot_pos, ctx.map, reach_adjacent=True
        )


class MineResourceGoal(Goal):
    """Navigate to extractor for target_resource and bump it.

    Tracks attempts at each extractor and marks them as failed if
    cargo doesn't increase after several bumps (extractor empty/broken).
    """

    name = "MineResource"
    # How many consecutive bumps without cargo increase before giving up on this extractor.
    # Keep high — miners should keep tapping as long as inventory is increasing.
    MAX_ATTEMPTS_PER_EXTRACTOR = 5

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Stop mining when the team is well-stocked
        if _team_resources_sufficient(ctx) and ctx.state.cargo_total == 0:
            if ctx.trace:
                ctx.trace.skip(self.name, "team resources sufficient, idling")
            return True
        return False

    def _choose_target_resource(self, ctx: SlankyContext) -> str:
        """Choose resource type with lowest team inventory for balanced production."""
        s = ctx.state
        team_inv = {
            "carbon": s.team_carbon,
            "oxygen": s.team_oxygen,
            "germanium": s.team_germanium,
            "silicon": s.team_silicon,
        }
        # Re-evaluate every 20 steps or when cargo is empty (just deposited)
        last_eval = ctx.blackboard.get("_resource_eval_step", -999)
        current = ctx.blackboard.get("target_resource")
        if current and ctx.step - last_eval < 20 and ctx.state.cargo_total > 0:
            return current
        ctx.blackboard["_resource_eval_step"] = ctx.step
        # Pick the resource with lowest team amount
        return min(team_inv, key=team_inv.get)  # type: ignore[arg-type]

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        target_resource = self._choose_target_resource(ctx)
        ctx.blackboard["target_resource"] = target_resource

        # Track cargo to detect successful mining
        prev_cargo = ctx.blackboard.get("prev_cargo", 0)
        current_cargo = ctx.state.cargo_total
        ctx.blackboard["prev_cargo"] = current_cargo

        # Find nearest usable extractor for this resource
        target_pos = self._find_extractor(ctx, target_resource)

        if target_pos is None:
            # Try any resource type
            for resource in RESOURCE_TYPES:
                if resource == target_resource:
                    continue
                target_pos = self._find_extractor(ctx, resource)
                if target_pos:
                    ctx.blackboard["target_resource"] = resource
                    ctx.blackboard["_target_resource_step"] = ctx.step
                    break

        if target_pos is None:
            # No extractors found — explore in agent-specific direction to discover them
            ctx.blackboard.pop("target_resource", None)
            directions = ["north", "east", "south", "west"]
            return ctx.navigator.explore(
                ctx.state.position,
                ctx.map,
                direction_bias=directions[ctx.agent_id % 4],
            )

        if ctx.trace:
            ctx.trace.nav_target = target_pos

        dist = _manhattan(ctx.state.position, target_pos)
        if dist <= 1:
            # Adjacent to extractor — track attempts
            attempts_key = f"mine_attempts_{target_pos}"
            attempts = ctx.blackboard.get(attempts_key, 0) + 1

            # Reset attempts if cargo increased (mining succeeded)
            if current_cargo > prev_cargo:
                ctx.blackboard[attempts_key] = 0
            else:
                ctx.blackboard[attempts_key] = attempts

                if attempts > self.MAX_ATTEMPTS_PER_EXTRACTOR:
                    # Mark as temporarily failed — will retry after cooldown
                    ctx.blackboard[f"mine_failed_{target_pos}"] = ctx.step
                    ctx.blackboard[attempts_key] = 0
                    # Also clear target resource to force re-evaluation
                    ctx.blackboard.pop("target_resource", None)
                    if ctx.trace:
                        ctx.trace.activate(self.name, f"giving up on {target_pos}")
                    return ctx.navigator.explore(
                        ctx.state.position,
                        ctx.map,
                        direction_bias=["north", "east", "south", "west"][
                            ctx.agent_id % 4
                        ],
                    )

            return _move_toward(ctx.state.position, target_pos)

        # Don't reset attempts when moving away - only reset on successful mine
        return ctx.navigator.get_action(
            ctx.state.position, target_pos, ctx.map, reach_adjacent=True
        )

    def _find_extractor(
        self, ctx: SlankyContext, resource: str
    ) -> Optional[tuple[int, int]]:
        """Find nearest usable extractor, avoiding crowded ones."""
        extractors = ctx.map.find(type=f"{resource}_extractor")
        usable = [
            (pos, e)
            for pos, e in extractors
            if e.properties.get("remaining_uses", 999) > 0
            and e.properties.get("inventory_amount", -1) != 0
            and not _extractor_recently_failed(ctx, pos)
        ]

        if not usable:
            return None

        # Sort by distance to agent
        usable.sort(key=lambda x: _manhattan(ctx.state.position, x[0]))

        # Prefer uncrowded extractors (skip those with >2 nearby agents)
        for pos, _ in usable:
            if not _extractor_crowded(ctx, pos):
                return pos
        # All crowded — fall back to nearest anyway
        return usable[0][0]


def _find_cogs_depot(ctx: SlankyContext) -> tuple[int, int] | None:
    """Find nearest hub or junction for depositing resources."""
    from cogas_agents.policy.scripted_agent.slanky.policy import SPAWN_POS  # noqa: PLC0415

    pos = ctx.state.position
    hub_filter = ctx.team_property_filter()

    def recently_failed(p: tuple[int, int]) -> bool:
        failed_step = ctx.blackboard.get(f"deposit_failed_{p}", -9999)
        return ctx.step - failed_step < 100

    candidates: list[tuple[int, tuple[int, int]]] = []
    for apos, _ in ctx.map.find(type_contains="hub", property_filter=hub_filter):
        if not recently_failed(apos):
            candidates.append((_manhattan(pos, apos), apos))

    for jpos, _ in ctx.map.find(
        type_contains="junction", property_filter={"alignment": ctx.my_alignment}
    ):
        if not recently_failed(jpos):
            candidates.append((_manhattan(pos, jpos), jpos))

    if not candidates:
        return SPAWN_POS
    candidates.sort()
    return candidates[0][1]
