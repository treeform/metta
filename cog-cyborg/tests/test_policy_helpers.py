from __future__ import annotations

import pytest
from cog_cyborg.policy.helpers import (
    direction_from_step,
    explore_offsets,
    format_position,
    greedy_step,
    manhattan,
    unstick_directions,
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
