from __future__ import annotations

import pytest
from cog_cyborg.policy.helpers import (
    KnownEntity,
    absolute_position,
    aligner_target_score,
    attr_int,
    attr_str,
    deposit_threshold,
    direction_from_step,
    explore_offsets,
    format_position,
    greedy_step,
    has_role_gear,
    heart_batch_target,
    heart_supply_capacity,
    inventory_signature,
    is_claimed_by_other,
    is_usable_recent_extractor,
    manhattan,
    needs_emergency_mining,
    phase_name,
    resource_priority,
    resource_total,
    retreat_threshold,
    role_vibe,
    scramble_target_score,
    should_batch_hearts,
    spawn_relative_station_target,
    team_can_afford_gear,
    team_can_refill_hearts,
    team_id,
    team_min_resource,
    unstick_directions,
    within_alignment_network,
)
from cog_cyborg.sdk_compat import (
    GridPosition,
    MettagridState,
    SelfState,
    SemanticEntity,
    TeamSummary,
)


def _make_state(
    *,
    inventory: dict[str, int] | None = None,
    attributes: dict[str, object] | None = None,
    team_summary: TeamSummary | None = None,
    step: int = 0,
) -> MettagridState:
    return MettagridState(
        game="cogsguard",
        step=step,
        self_state=SelfState(
            entity_id="agent-0",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes=attributes or {},
            inventory=inventory or {},
        ),
        visible_entities=[],
        team_summary=team_summary,
    )


def _make_entity(*, attributes: dict[str, object] | None = None) -> SemanticEntity:
    return SemanticEntity(
        entity_id="test-entity",
        entity_type="junction",
        position=GridPosition(x=5, y=5),
        labels=[],
        attributes=attributes or {},
    )


class TestManhattan:
    def test_same_point(self):
        assert manhattan((0, 0), (0, 0)) == 0

    def test_horizontal(self):
        assert manhattan((0, 0), (5, 0)) == 5

    def test_vertical(self):
        assert manhattan((0, 0), (0, 3)) == 3

    def test_diagonal(self):
        assert manhattan((1, 2), (4, 6)) == 7

    def test_negative_coords(self):
        assert manhattan((-3, -2), (3, 2)) == 10


class TestDirectionFromStep:
    def test_east(self):
        assert direction_from_step((5, 5), (6, 5)) == "east"

    def test_west(self):
        assert direction_from_step((5, 5), (4, 5)) == "west"

    def test_south(self):
        assert direction_from_step((5, 5), (5, 6)) == "south"

    def test_north(self):
        assert direction_from_step((5, 5), (5, 4)) == "north"

    def test_non_adjacent_raises(self):
        with pytest.raises(ValueError, match="Non-adjacent"):
            direction_from_step((0, 0), (2, 0))

    def test_same_position_raises(self):
        with pytest.raises(ValueError, match="Non-adjacent"):
            direction_from_step((3, 3), (3, 3))


class TestFormatPosition:
    def test_basic(self):
        assert format_position((10, 20)) == "10,20"

    def test_negative(self):
        assert format_position((-5, 3)) == "-5,3"


class TestGreedyStep:
    def test_moves_toward_target(self):
        result = greedy_step((0, 0), (3, 0), set())
        assert result == (1, 0)

    def test_avoids_blocked(self):
        result = greedy_step((0, 0), (1, 0), {(1, 0)})
        # Should pick an unblocked neighbor that minimizes distance
        assert result is not None
        assert result != (1, 0)

    def test_all_blocked_returns_none(self):
        blocked = {(1, 0), (-1, 0), (0, 1), (0, -1)}
        assert greedy_step((0, 0), (5, 5), blocked) is None

    def test_prefers_closer_neighbor(self):
        # Target is to the east — should prefer (1, 0) over other options
        result = greedy_step((0, 0), (5, 0), set())
        assert result == (1, 0)


class TestExploreOffsets:
    def test_miner(self):
        offsets = explore_offsets("miner")
        assert len(offsets) == 4
        assert (-28, -28) in offsets

    def test_scrambler(self):
        offsets = explore_offsets("scrambler")
        assert len(offsets) == 4
        assert (36, -36) in offsets

    def test_aligner_is_default(self):
        offsets = explore_offsets("aligner")
        assert len(offsets) == 8

    def test_unknown_role_gets_aligner_offsets(self):
        assert explore_offsets("scout") == explore_offsets("aligner")


class TestUnstickDirections:
    def test_returns_four_directions(self):
        result = unstick_directions(0, 0)
        assert len(result) == 4
        assert set(result) == {"north", "east", "south", "west"}

    def test_varies_by_agent_id(self):
        assert unstick_directions(0, 0) != unstick_directions(1, 0)

    def test_varies_by_step(self):
        assert unstick_directions(0, 0) != unstick_directions(0, 1)

    def test_cycles_every_four(self):
        assert unstick_directions(0, 0) == unstick_directions(0, 4)


# ---------------------------------------------------------------------------
# Entity attribute access
# ---------------------------------------------------------------------------


class TestAbsolutePosition:
    def test_reads_global_attributes(self):
        state = _make_state(attributes={"global_x": 10, "global_y": 20})
        assert absolute_position(state) == (10, 20)

    def test_defaults_to_zero(self):
        state = _make_state()
        assert absolute_position(state) == (0, 0)


class TestAttrInt:
    def test_returns_int_value(self):
        entity = _make_entity(attributes={"hp": 42})
        assert attr_int(entity, "hp") == 42

    def test_returns_default_when_missing(self):
        entity = _make_entity()
        assert attr_int(entity, "hp", 99) == 99


class TestAttrStr:
    def test_returns_string(self):
        entity = _make_entity(attributes={"team": "cogs"})
        assert attr_str(entity, "team") == "cogs"

    def test_returns_none_when_missing(self):
        entity = _make_entity()
        assert attr_str(entity, "team") is None


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


class TestHasRoleGear:
    def test_has_gear(self):
        state = _make_state(inventory={"miner": 1})
        assert has_role_gear(state, "miner") is True

    def test_no_gear(self):
        state = _make_state(inventory={})
        assert has_role_gear(state, "miner") is False


class TestResourceTotal:
    def test_sums_elements(self):
        state = _make_state(
            inventory={"carbon": 10, "oxygen": 5, "germanium": 3, "silicon": 2}
        )
        assert resource_total(state) == 20

    def test_zero_when_empty(self):
        state = _make_state()
        assert resource_total(state) == 0


class TestDepositThreshold:
    def test_with_miner_gear(self):
        state = _make_state(inventory={"miner": 1})
        assert deposit_threshold(state) == 40

    def test_without_miner_gear(self):
        state = _make_state()
        assert deposit_threshold(state) == 4


class TestTeamId:
    def test_from_team_summary(self):
        state = _make_state(team_summary=TeamSummary(team_id="cogs"))
        assert team_id(state) == "cogs"

    def test_fallback_to_attribute(self):
        state = _make_state(attributes={"team": "clips"})
        assert team_id(state) == "clips"


class TestTeamMinResource:
    def test_returns_minimum(self):
        inv = {"carbon": 10, "oxygen": 5, "germanium": 8, "silicon": 3}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert team_min_resource(state) == 3

    def test_no_team_returns_zero(self):
        state = _make_state()
        assert team_min_resource(state) == 0


class TestNeedsEmergencyMining:
    def test_true_when_low(self):
        inv = {"carbon": 2, "oxygen": 2, "germanium": 2, "silicon": 2}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert needs_emergency_mining(state) is True

    def test_false_when_sufficient(self):
        inv = {"carbon": 10, "oxygen": 10, "germanium": 10, "silicon": 10}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert needs_emergency_mining(state) is False


class TestResourcePriority:
    def test_biased_resource_first_when_tied(self):
        inv = {"carbon": 5, "oxygen": 5, "germanium": 5, "silicon": 5}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        result = resource_priority(state, resource_bias="oxygen")
        assert result[0] == "oxygen"

    def test_lowest_resource_first(self):
        inv = {"carbon": 10, "oxygen": 1, "germanium": 5, "silicon": 5}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        result = resource_priority(state, resource_bias="carbon")
        assert result[0] == "oxygen"


class TestInventorySignature:
    def test_sorted_tuple(self):
        state = _make_state(inventory={"carbon": 5, "aligner": 1})
        sig = inventory_signature(state)
        assert sig == (("aligner", 1), ("carbon", 5))


class TestRoleVibe:
    def test_known_roles(self):
        assert role_vibe("aligner") == "change_vibe_aligner"
        assert role_vibe("miner") == "change_vibe_miner"

    def test_unknown_role(self):
        assert role_vibe("unknown") == "change_vibe_default"


class TestRetreatThreshold:
    def test_late_game_aligner_boost(self):
        state = _make_state(step=3000, inventory={"aligner": 1, "hp": 100})
        threshold_early = retreat_threshold(
            _make_state(step=100, inventory={"aligner": 1}), "aligner"
        )
        threshold_late = retreat_threshold(state, "aligner")
        assert threshold_late > threshold_early

    def test_no_gear_penalty(self):
        state_gear = _make_state(inventory={"miner": 1})
        state_no_gear = _make_state(inventory={})
        assert retreat_threshold(state_no_gear, "miner") > retreat_threshold(
            state_gear, "miner"
        )


class TestPhaseName:
    def test_retreat_on_low_hp(self):
        state = _make_state(inventory={"hp": 1, "miner": 1})
        assert phase_name(state, "miner") == "retreat"

    def test_economy_for_healthy_miner(self):
        state = _make_state(inventory={"hp": 100, "miner": 1})
        assert phase_name(state, "miner") == "economy"

    def test_deposit_when_full(self):
        inv = {
            "hp": 100,
            "miner": 1,
            "carbon": 20,
            "oxygen": 10,
            "germanium": 10,
            "silicon": 10,
        }
        state = _make_state(inventory=inv)
        assert phase_name(state, "miner") == "deposit"

    def test_hearts_phase_for_aligner(self):
        state = _make_state(inventory={"hp": 100, "aligner": 1, "heart": 0})
        assert phase_name(state, "aligner") == "hearts"

    def test_expand_for_aligner_with_hearts(self):
        state = _make_state(inventory={"hp": 100, "aligner": 1, "heart": 3})
        assert phase_name(state, "aligner") == "expand"


class TestHeartBatchTarget:
    def test_aligner_target(self):
        state = _make_state()
        assert heart_batch_target(state, "aligner") == 4

    def test_aligner_late_game_reduction(self):
        state = _make_state(step=3500)
        assert heart_batch_target(state, "aligner") == 3

    def test_unknown_role_zero(self):
        state = _make_state()
        assert heart_batch_target(state, "miner") == 0


class TestTeamCanAffordGear:
    def test_affordable(self):
        inv = {"carbon": 50, "oxygen": 50, "germanium": 50, "silicon": 50}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert team_can_afford_gear(state, "aligner") is True

    def test_no_team_summary(self):
        state = _make_state()
        assert team_can_afford_gear(state, "aligner") is False


class TestTeamCanRefillHearts:
    def test_has_hearts_in_inventory(self):
        inv = {"heart": 1}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert team_can_refill_hearts(state) is True

    def test_can_craft_hearts(self):
        inv = {"carbon": 10, "oxygen": 10, "germanium": 10, "silicon": 10}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert team_can_refill_hearts(state) is True

    def test_cannot_refill(self):
        inv = {"carbon": 1}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert team_can_refill_hearts(state) is False


class TestHeartSupplyCapacity:
    def test_hearts_plus_craftable(self):
        inv = {"heart": 2, "carbon": 14, "oxygen": 14, "germanium": 14, "silicon": 14}
        state = _make_state(
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv)
        )
        assert heart_supply_capacity(state) == 4  # 2 existing + 14//7 = 2 craftable

    def test_no_team(self):
        state = _make_state()
        assert heart_supply_capacity(state) == 0


class TestShouldBatchHearts:
    def test_true_when_adjacent_with_partial_hearts(self):
        inv = {"heart": 5, "carbon": 10, "oxygen": 10, "germanium": 10, "silicon": 10}
        state = _make_state(
            attributes={"global_x": 0, "global_y": 0},
            inventory={"hp": 100, "aligner": 1, "heart": 2},
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv),
        )
        assert should_batch_hearts(state, role="aligner", hub_position=(0, 1)) is True

    def test_false_when_no_hub(self):
        state = _make_state(inventory={"heart": 2})
        assert should_batch_hearts(state, role="aligner", hub_position=None) is False

    def test_false_when_far_from_hub(self):
        inv = {"heart": 5, "carbon": 10, "oxygen": 10, "germanium": 10, "silicon": 10}
        state = _make_state(
            attributes={"global_x": 0, "global_y": 0},
            inventory={"heart": 2},
            team_summary=TeamSummary(team_id="cogs", shared_inventory=inv),
        )
        assert (
            should_batch_hearts(state, role="aligner", hub_position=(10, 10)) is False
        )


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


def _make_known_entity(
    *,
    entity_type: str = "junction",
    x: int = 0,
    y: int = 0,
    team: str | None = None,
    last_seen_step: int = 0,
) -> KnownEntity:
    return KnownEntity(
        entity_type=entity_type,
        global_x=x,
        global_y=y,
        labels=(),
        team=team,
        owner=None,
        last_seen_step=last_seen_step,
        attributes={},
    )


class TestKnownEntity:
    def test_position_property(self):
        entity = _make_known_entity(x=3, y=7)
        assert entity.position == (3, 7)


# ---------------------------------------------------------------------------
# Targeting
# ---------------------------------------------------------------------------


class TestWithinAlignmentNetwork:
    def test_near_hub(self):
        hub = _make_known_entity(entity_type="hub", x=10, y=10)
        assert within_alignment_network((10, 11), [hub]) is True

    def test_far_from_all(self):
        hub = _make_known_entity(entity_type="hub", x=10, y=10)
        assert within_alignment_network((100, 100), [hub]) is False

    def test_empty_sources(self):
        assert within_alignment_network((0, 0), []) is False


class TestAlignerTargetScore:
    def test_closer_is_better(self):
        near = _make_known_entity(x=2, y=0)
        far = _make_known_entity(x=20, y=0)
        score_near = aligner_target_score(
            current_position=(0, 0),
            candidate=near,
            unreachable=[],
            enemy_junctions=[],
            claimed_by_other=False,
        )
        score_far = aligner_target_score(
            current_position=(0, 0),
            candidate=far,
            unreachable=[],
            enemy_junctions=[],
            claimed_by_other=False,
        )
        assert score_near < score_far

    def test_claimed_penalty(self):
        candidate = _make_known_entity(x=5, y=0)
        unclaimed = aligner_target_score(
            current_position=(0, 0),
            candidate=candidate,
            unreachable=[],
            enemy_junctions=[],
            claimed_by_other=False,
        )
        claimed = aligner_target_score(
            current_position=(0, 0),
            candidate=candidate,
            unreachable=[],
            enemy_junctions=[],
            claimed_by_other=True,
        )
        assert claimed > unclaimed


class TestIsClaimedByOther:
    def test_unclaimed(self):
        assert (
            is_claimed_by_other(
                claims={},
                candidate=(5, 5),
                agent_id=0,
                step=10,
            )
            is False
        )

    def test_claimed_by_self(self):
        claims = {(5, 5): (0, 5)}
        assert (
            is_claimed_by_other(
                claims=claims,
                candidate=(5, 5),
                agent_id=0,
                step=10,
            )
            is False
        )

    def test_claimed_by_other_recent(self):
        claims = {(5, 5): (1, 5)}
        assert (
            is_claimed_by_other(
                claims=claims,
                candidate=(5, 5),
                agent_id=0,
                step=10,
            )
            is True
        )

    def test_stale_claim(self):
        claims = {(5, 5): (1, 0)}
        assert (
            is_claimed_by_other(
                claims=claims,
                candidate=(5, 5),
                agent_id=0,
                step=100,
            )
            is False
        )


class TestIsUsableRecentExtractor:
    def test_recent(self):
        entity = _make_known_entity(last_seen_step=90)
        assert is_usable_recent_extractor(entity, step=100) is True

    def test_stale(self):
        entity = _make_known_entity(last_seen_step=0)
        assert is_usable_recent_extractor(entity, step=1000) is False


class TestScrambleTargetScore:
    def test_closer_is_better(self):
        near = _make_known_entity(x=2, y=0)
        far = _make_known_entity(x=20, y=0)
        score_near = scramble_target_score(
            current_position=(0, 0),
            hub_position=(0, 0),
            candidate=near,
            neutral_junctions=[],
        )
        score_far = scramble_target_score(
            current_position=(0, 0),
            hub_position=(0, 0),
            candidate=far,
            neutral_junctions=[],
        )
        assert score_near < score_far


class TestSpawnRelativeStationTarget:
    def test_known_role_and_agent(self):
        result = spawn_relative_station_target(0, "aligner")
        assert result == (-3, 7)

    def test_unknown_role(self):
        assert spawn_relative_station_target(0, "scout") is None

    def test_unknown_agent_id(self):
        assert spawn_relative_station_target(99, "aligner") is None
