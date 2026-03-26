"""Aligner goals — align neutral junctions (full-map targeting)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from cogas_agents.policy.scripted_agent.slanky.navigator import _manhattan, _move_toward
from mettagrid.simulator import Action

from .gear import GetGearGoal

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext

JUNCTION_AOE_RANGE = 10
_STALE_ALIGNMENT = object()


class GetAlignerGearGoal(GetGearGoal):
    """Get aligner gear (costs C3 O1 G1 S1 from team).

    min_step: delay gear acquisition (default 0 = immediate).
    Generalists use min_step=200 so agents mine first.
    """

    def __init__(self, min_step: int = 0) -> None:
        super().__init__(
            gear_attr="aligner_gear",
            station_type="aligner",
            goal_name="GetAlignerGear",
            gear_cost={"carbon": 3, "oxygen": 1, "germanium": 1, "silicon": 1},
            min_step=min_step,
        )


class AlignJunctionGoal(Goal):
    """Find and align a neutral junction to cogs.

    Tracks attempts per junction to avoid getting stuck on one that
    can't be captured (e.g., already aligned but map hasn't updated).

    Anti-scramble: detects junctions we aligned that got scrambled back,
    and deprioritizes them in favor of uncontested junctions.
    """

    name = "AlignJunction"
    MAX_ATTEMPTS_PER_TARGET = 5
    MAX_NAV_STEPS_PER_TARGET = (
        40  # Faster pivot to new junctions when one is unreachable
    )
    COOLDOWN_STEPS = 50
    # Anti-scramble parameters
    FUTILE_REALIGN_PENALTY = (
        20.0  # Distance penalty for re-aligning contested junctions
    )
    FUTILE_REALIGN_WINDOW = 500  # Steps to remember a junction was contested
    MAX_FUTILE_ATTEMPTS = 2  # After this many scramble-backs, heavily penalize junction

    def __init__(
        self,
        frontier_late_step: int = 5000,
        frontier_distance_weight_early: float = 1.0,
        frontier_distance_weight_late: float = 2.5,
    ) -> None:
        self._frontier_late_step = frontier_late_step
        self._frontier_distance_weight_early = frontier_distance_weight_early
        self._frontier_distance_weight_late = frontier_distance_weight_late

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # Can't align without gear and a heart
        if not ctx.state.aligner_gear:
            if ctx.trace:
                ctx.trace.skip(self.name, "no gear")
            return True
        if ctx.state.heart < 1:
            if ctx.trace:
                ctx.trace.skip(self.name, "no heart")
            return True
        return False

    def _track_contested_junctions(self, ctx: SlankyContext) -> None:
        """Track junctions we aligned that got scrambled back (anti-scramble)."""
        # Track junctions we've successfully aligned (heart spent = junction action)
        prev_heart = ctx.blackboard.get("_align_prev_heart", 0)
        if ctx.state.heart < prev_heart and ctx.state.aligner_gear:
            nav_target = ctx.blackboard.get("_align_nav_target")
            if nav_target is not None:
                aligned_set = ctx.blackboard.setdefault("_aligned_junctions", {})
                aligned_set[nav_target] = ctx.step
            # Alignment happened — invalidate target cache so we immediately
            # retarget instead of bumping the just-aligned junction for 5 ticks.
            ctx.blackboard["_align_cache_step"] = -999
        ctx.blackboard["_align_prev_heart"] = ctx.state.heart

        # Detect junctions we aligned that got scrambled back
        aligned_junctions = ctx.blackboard.get("_aligned_junctions", {})
        contested = ctx.blackboard.setdefault("_contested_junctions", {})

        for jpos, aligned_step in list(aligned_junctions.items()):
            if ctx.step - aligned_step > self.FUTILE_REALIGN_WINDOW:
                del aligned_junctions[jpos]
                continue
            fresh_alignment = self._fresh_alignment_after(ctx, jpos, aligned_step)
            if (
                fresh_alignment is _STALE_ALIGNMENT
                or fresh_alignment == ctx.my_alignment
            ):
                continue
            count = contested.get(jpos, 0) + 1
            contested[jpos] = count
            del aligned_junctions[jpos]

    def _fresh_alignment_after(
        self,
        ctx: SlankyContext,
        jpos: tuple[int, int],
        aligned_step: int,
    ) -> str | None | object:
        """Return fresh post-align alignment, or a sentinel if observations are stale."""
        for found_pos, e in ctx.map.find(type_contains="junction"):
            if found_pos != jpos:
                continue
            if e.last_seen <= aligned_step:
                return _STALE_ALIGNMENT
            return e.properties.get("alignment")
        shared_junctions = ctx.shared.get("_shared_junctions", {})
        if jpos in shared_junctions:
            alignment, seen_step = shared_junctions[jpos]
            if seen_step <= aligned_step:
                return _STALE_ALIGNMENT
            return alignment
        return _STALE_ALIGNMENT

    def _explore_for_junctions(self, ctx: SlankyContext) -> Action:
        """Explore the map to discover new junctions."""
        return ctx.navigator.explore(
            ctx.state.position,
            ctx.map,
            direction_bias=["north", "east", "south", "west"][ctx.agent_id % 4],
        )

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        # Track anti-scramble contested junctions
        self._track_contested_junctions(ctx)

        nav_key = "_align_nav_steps"
        nav_target_key = "_align_nav_target"
        nav_steps = ctx.blackboard.get(nav_key, 0) + 1
        ctx.blackboard[nav_key] = nav_steps

        # Full-map junction scan — no hub connectivity constraint
        target = self._find_best_target(ctx)
        if target is None:
            ctx.blackboard[nav_key] = 0
            if ctx.state.heart > 0:
                # Has hearts but no known neutral junctions — explore to find more.
                # Exploring is far more valuable than mining at 1x rate (4 cargo cap).
                return self._explore_for_junctions(ctx)
            # No hearts — fall through to mining goals to build resources
            return None

        # Reset nav counter if target changed
        prev_target = ctx.blackboard.get(nav_target_key)
        if prev_target != target:
            ctx.blackboard[nav_key] = 0
            nav_steps = 0
        ctx.blackboard[nav_target_key] = target

        # Nav timeout — mark target as failed
        if nav_steps > self.MAX_NAV_STEPS_PER_TARGET:
            failed_key = f"align_failed_{target}"
            ctx.blackboard[failed_key] = ctx.step
            ctx.blackboard[nav_key] = 0
            if ctx.trace:
                ctx.trace.activate(self.name, f"nav timeout on {target}")
            return self._explore_for_junctions(ctx)

        if ctx.trace:
            ctx.trace.nav_target = target

        dist = _manhattan(ctx.state.position, target)
        if dist <= 1:
            # Track attempts on this specific junction
            attempts_key = f"align_attempts_{target}"
            attempts = ctx.blackboard.get(attempts_key, 0) + 1
            ctx.blackboard[attempts_key] = attempts

            if attempts > self.MAX_ATTEMPTS_PER_TARGET:
                # Mark this junction as failed temporarily
                failed_key = f"align_failed_{target}"
                ctx.blackboard[failed_key] = ctx.step
                ctx.blackboard[attempts_key] = 0
                if ctx.trace:
                    ctx.trace.activate(self.name, f"giving up on {target}")
                return self._explore_for_junctions(ctx)

            if ctx.trace:
                ctx.trace.activate(
                    self.name, f"bump {attempts}/{self.MAX_ATTEMPTS_PER_TARGET}"
                )
            return _move_toward(ctx.state.position, target)

        # Not adjacent - reset attempts for this target
        attempts_key = f"align_attempts_{target}"
        ctx.blackboard[attempts_key] = 0
        return ctx.navigator.get_action(
            ctx.state.position, target, ctx.map, reach_adjacent=True
        )

    # Hysteresis: only switch targets if new one is this many cells closer
    # (base value — overridden by distance-aware logic in _find_best_target)
    TARGET_SWITCH_THRESHOLD = 3

    # Network connectivity: closure query uses maxDistance(max(15,25))=25 for ALL edges.
    # Both hub-to-junction and junction-to-junction use 25 cells.
    JUNCTION_ALIGN_DISTANCE = 25  # Closure query edge filter (actual game value)
    HUB_ALIGN_DISTANCE = 25  # Same as JUNCTION_ALIGN_DISTANCE
    UNREACHABLE_PENALTY = (
        200.0  # v72 (penalty=200) best self-play at 9.50. Testing with nav fixes.
    )

    # Coordination penalty for junctions claimed by other aligners
    CLAIMED_PENALTY = 15.0

    # Enemy AoE penalty: junctions near enemy territory drain 2x HP, making
    # them riskier to capture. Prefer safe junctions to grow network first.
    ENEMY_AOE_PENALTY = 8.0

    # Network expansion: bonus for junctions that bring more neutral junctions into alignable range
    EXPANSION_BONUS_PER_JUNCTION = 2.0  # Discount per newly-reachable neutral junction
    MAX_EXPANSION_BONUS = 15.0  # Cap the total bonus

    # Frontier distance penalty: junctions far from any friendly safe zone are
    # dangerous because HP drains 1-2/step outside safe zones. Agents sent deep
    # into hostile territory die before reaching their target.
    # Phase-aware: aggressive early (low penalty), cautious late (high penalty).
    # Early game has mostly neutral territory (1 HP/step), late game has enemy AoE (2 HP/step).
    FRONTIER_DISTANCE_WEIGHT_EARLY = 1.0  # Stay aggressive through the midgame
    FRONTIER_DISTANCE_WEIGHT_LATE = (
        2.5  # Softer late clamp held more junction reward on 10k runs
    )
    FRONTIER_LATE_STEP = 5000

    # Cache _find_best_target for N ticks to reduce per-tick computation.
    # Junction alignments and network changes are slow (multi-tick), so
    # re-evaluating every tick is wasteful. 5-tick cache reduces O(n*m)
    # scoring by 80% with minimal targeting staleness.
    _TARGET_CACHE_TICKS = 5

    def _find_best_target(self, ctx: SlankyContext) -> tuple[int, int] | None:
        """Find nearest alignable neutral junction with network-aware scoring.

        Prioritizes junctions within the alignable network (within 15 cells of
        a cogs junction or 25 cells of hub). Junctions outside this range get
        a heavy distance penalty since they can't be aligned until the network
        grows closer.

        Coordinates with other aligners via shared state to avoid targeting
        the same junction (wastes hearts).

        Results are cached for _TARGET_CACHE_TICKS ticks to reduce computation.
        """
        # Return cached target if still fresh (use _align_cache_step as sentinel)
        cache_step = ctx.blackboard.get("_align_cache_step", -999)
        if ctx.step - cache_step < self._TARGET_CACHE_TICKS:
            return ctx.blackboard.get("_align_cached_result")  # May be None

        result = self._find_best_target_impl(ctx)
        ctx.blackboard["_align_cache_step"] = ctx.step
        ctx.blackboard["_align_cached_result"] = result
        return result

    def _find_best_target_impl(self, ctx: SlankyContext) -> tuple[int, int] | None:
        """Full target computation (called every _TARGET_CACHE_TICKS ticks)."""
        pos = ctx.state.position
        nav_target_key = "_align_nav_target"
        current_target = ctx.blackboard.get(nav_target_key)
        contested = ctx.blackboard.get("_contested_junctions", {})

        # Coordination: get claimed junctions from shared state
        claimed = ctx.shared.get("_claimed_junctions", {})
        # Clean up stale claims (from previous steps or dead agents)
        stale_keys = [k for k, (aid, step) in claimed.items() if ctx.step - step > 60]
        for k in stale_keys:
            del claimed[k]

        def recently_failed(p: tuple[int, int]) -> bool:
            failed_step = ctx.blackboard.get(f"align_failed_{p}", -9999)
            return ctx.step - failed_step < self.COOLDOWN_STEPS

        def assumed_aligned(p: tuple[int, int]) -> bool:
            aligned_step = ctx.blackboard.get("_aligned_junctions", {}).get(p)
            if aligned_step is None:
                return False
            if ctx.step - aligned_step > self.FUTILE_REALIGN_WINDOW:
                return False
            fresh_alignment = self._fresh_alignment_after(ctx, p, aligned_step)
            return (
                fresh_alignment is _STALE_ALIGNMENT
                or fresh_alignment == ctx.my_alignment
            )

        def is_valid_target(p: tuple[int, int]) -> bool:
            """Check if a junction is still valid (neutral, not failed)."""
            if recently_failed(p):
                return False
            if assumed_aligned(p):
                return False
            for jpos, e in ctx.map.find(type_contains="junction"):
                if jpos == p:
                    return e.properties.get("alignment") is None
            # Check shared junctions if not in local map
            shared_junctions = ctx.shared.get("_shared_junctions", {})
            if p in shared_junctions:
                alignment, _ = shared_junctions[p]
                return alignment is None
            return False

        # Build network: hub positions and cogs-aligned junction positions (separate for distance thresholds)
        hub_filter = ctx.team_property_filter()
        hub_positions: list[tuple[int, int]] = [
            hpos
            for hpos, _ in ctx.map.find(type_contains="hub", property_filter=hub_filter)
        ]
        cogs_junctions_set: set[tuple[int, int]] = set()
        for jpos, _ in ctx.map.find(
            type_contains="junction", property_filter={"alignment": ctx.my_alignment}
        ):
            cogs_junctions_set.add(jpos)

        # Collect all neutral junction positions (local + shared) for expansion scoring
        all_neutral: set[tuple[int, int]] = set()
        shared_junctions = ctx.shared.get("_shared_junctions", {})
        local_junctions: set[tuple[int, int]] = set()
        for jpos, e in ctx.map.find(type_contains="junction"):
            local_junctions.add(jpos)
            if e.properties.get("alignment") is None:
                all_neutral.add(jpos)
        for jpos, (alignment, seen_step) in shared_junctions.items():
            if ctx.step - seen_step > 2000:
                continue
            if alignment is None:
                all_neutral.add(jpos)
            elif alignment == ctx.my_alignment:
                # Include nearby cogs-aligned junctions discovered by other agents
                # in network connectivity check — avoids false UNREACHABLE_PENALTY.
                # Cap at 50 cells from agent to limit is_alignable iteration cost.
                if _manhattan(jpos, pos) <= 50:
                    cogs_junctions_set.add(jpos)
        cogs_junctions: list[tuple[int, int]] = list(cogs_junctions_set)

        def is_alignable(p: tuple[int, int]) -> bool:
            """Check if junction is within alignable range (25 of cogs junction or 25 of hub)."""
            for hpos in hub_positions:
                if _manhattan(p, hpos) <= self.HUB_ALIGN_DISTANCE:
                    return True
            for jpos in cogs_junctions:
                if _manhattan(p, jpos) <= self.JUNCTION_ALIGN_DISTANCE:
                    return True
            return False

        # Pre-compute alignability for all neutral junctions (avoids O(n*m) repeated calls)
        alignable_neutrals = {jpos for jpos in all_neutral if is_alignable(jpos)}
        unreachable_neutrals = all_neutral - alignable_neutrals

        # Pre-compute enemy junction positions for AoE danger scoring
        enemy_junctions: list[tuple[int, int]] = [
            jpos
            for jpos, _ in ctx.map.find(
                type_contains="junction",
                property_filter={"alignment": ctx.enemy_alignment},
            )
        ]

        def _expansion_bonus(candidate: tuple[int, int]) -> float:
            """Count neutral junctions that would become alignable if candidate is aligned."""
            count = 0
            for npos in unreachable_neutrals:
                if npos == candidate:
                    continue
                if _manhattan(candidate, npos) <= self.JUNCTION_ALIGN_DISTANCE:
                    count += 1
            return min(
                count * self.EXPANSION_BONUS_PER_JUNCTION, self.MAX_EXPANSION_BONUS
            )

        # Pre-compute friendly positions for frontier distance calculation
        friendly_positions = list(hub_positions) + cogs_junctions

        def _frontier_distance(jpos: tuple[int, int]) -> float:
            """Distance from junction to nearest friendly safe zone edge.

            Returns 0 if junction is within AOE of a friendly structure,
            otherwise returns excess distance beyond AOE range.
            """
            if not friendly_positions:
                return 50.0  # Max penalty when no friendly structures known
            min_dist = min(_manhattan(jpos, fp) for fp in friendly_positions)
            return max(0.0, float(min_dist) - JUNCTION_AOE_RANGE)

        def _score_candidate(jpos: tuple[int, int]) -> float:
            """Score a candidate junction (lower = better)."""
            dist = float(_manhattan(pos, jpos))
            if jpos not in alignable_neutrals:
                dist += self.UNREACHABLE_PENALTY
            contest_count = contested.get(jpos, 0)
            if contest_count >= self.MAX_FUTILE_ATTEMPTS:
                dist += 100.0
            elif contest_count > 0:
                dist += self.FUTILE_REALIGN_PENALTY * contest_count
            if jpos in claimed:
                claim_aid, _ = claimed[jpos]
                if claim_aid != ctx.agent_id:
                    dist += self.CLAIMED_PENALTY
            # Network expansion: bonus for frontier junctions
            dist -= _expansion_bonus(jpos)
            # Enemy AoE penalty: junctions near enemy territory are dangerous (2x HP drain)
            for ejpos in enemy_junctions:
                if _manhattan(jpos, ejpos) <= JUNCTION_AOE_RANGE:
                    dist += self.ENEMY_AOE_PENALTY
                    break
            # Frontier distance penalty: strongly prefer junctions near our safe zones.
            # Phase-aware: aggressive early, cautious late.
            frontier_weight = (
                self._frontier_distance_weight_early
                if ctx.step < self._frontier_late_step
                else self._frontier_distance_weight_late
            )
            dist += _frontier_distance(jpos) * frontier_weight
            return dist

        # Find all neutral junctions with network-aware + anti-scramble + coordination + expansion scoring
        candidates: list[tuple[float, tuple[int, int]]] = []
        for jpos in list(all_neutral):
            if jpos not in local_junctions:
                continue  # Handle shared-only junctions below
            if recently_failed(jpos):
                continue
            if assumed_aligned(jpos):
                continue
            candidates.append((_score_candidate(jpos), jpos))

        # Also consider junctions discovered by other agents via shared state
        for jpos in list(all_neutral):
            if jpos in local_junctions:
                continue  # Already handled above
            if recently_failed(jpos):
                continue
            if assumed_aligned(jpos):
                continue
            candidates.append((_score_candidate(jpos), jpos))

        if not candidates:
            return None

        candidates.sort()
        nearest_dist, nearest_target = candidates[0]

        # Target persistence with hysteresis
        if current_target is not None and is_valid_target(current_target):
            current_dist = float(_manhattan(pos, current_target))
            # Check alignability of current target
            if not is_alignable(current_target):
                current_dist += self.UNREACHABLE_PENALTY
            contest_count = contested.get(current_target, 0)
            current_dist += self.FUTILE_REALIGN_PENALTY * contest_count
            raw_dist = float(_manhattan(pos, current_target))
            if raw_dist < 10:
                threshold = 5.0
            elif raw_dist < 25:
                threshold = 3.0
            else:
                threshold = 2.0
            if current_dist - nearest_dist < threshold:
                # Register/refresh claim
                ctx.shared.setdefault("_claimed_junctions", {})[current_target] = (
                    ctx.agent_id,
                    ctx.step,
                )
                return current_target

        # Register claim on new target
        ctx.shared.setdefault("_claimed_junctions", {})[nearest_target] = (
            ctx.agent_id,
            ctx.step,
        )
        return nearest_target
