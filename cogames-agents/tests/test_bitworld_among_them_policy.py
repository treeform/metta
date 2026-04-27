from __future__ import annotations

import gymnasium as gym
import numpy as np
from cogames_agents.policy.bitworld_among_them import BitWorldAmongThemScoutPolicy

from mettagrid.bitworld import (
    BITWORLD_ACTION_COUNT,
    PACKED_FRAME_SHAPE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    bitworld_action_index,
    bitworld_action_names,
    encode_buttons,
)
from mettagrid.policy.loader import resolve_policy_class_path
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def test_bitworld_among_them_scout_chases_task_radar() -> None:
    policy = BitWorldAmongThemScoutPolicy(_bitworld_policy_env_info())
    observations = np.zeros((2, 4, SCREEN_HEIGHT, SCREEN_WIDTH), dtype=np.uint8)
    observations[0, -1, SCREEN_HEIGHT // 2, -1] = 8
    observations[1, -1, 0, SCREEN_WIDTH // 2] = 8
    actions = np.full(2, -1, dtype=np.int32)

    policy.step_batch(observations, actions)

    assert actions.tolist() == [
        bitworld_action_index(encode_buttons(("right", "a"))),
        bitworld_action_index(encode_buttons(("up", "a"))),
    ]


def test_bitworld_among_them_scout_patrols_without_radar() -> None:
    policy = BitWorldAmongThemScoutPolicy(_bitworld_policy_env_info(), seed=36)
    observations = np.zeros((1, 4, SCREEN_HEIGHT, SCREEN_WIDTH), dtype=np.uint8)
    actions = np.full(1, -1, dtype=np.int32)

    policy.step_batch(observations, actions)

    assert actions[0] == bitworld_action_index(encode_buttons(("down", "a")))


def test_bitworld_among_them_scout_accepts_packed_frames() -> None:
    policy = BitWorldAmongThemScoutPolicy(_bitworld_policy_env_info())
    observations = np.zeros((1, *PACKED_FRAME_SHAPE), dtype=np.uint8)
    frame_index = (SCREEN_HEIGHT // 2) * SCREEN_WIDTH + (SCREEN_WIDTH - 1)
    byte_index = frame_index // 2
    observations[0, byte_index] = 8 << 4
    actions = np.full(1, -1, dtype=np.int32)

    policy.step_batch(observations, actions)

    assert actions[0] == bitworld_action_index(encode_buttons(("right", "a")))


def test_bitworld_among_them_scout_short_name_resolves() -> None:
    assert (
        resolve_policy_class_path("bitworld_among_them_scout")
        == "cogames_agents.policy.bitworld_among_them.BitWorldAmongThemScoutPolicy"
    )


def _bitworld_policy_env_info() -> PolicyEnvInterface:
    return PolicyEnvInterface.from_spaces(
        observation_space=gym.spaces.Box(low=0, high=15, shape=(4, SCREEN_HEIGHT, SCREEN_WIDTH), dtype=np.uint8),
        action_space=gym.spaces.Discrete(BITWORLD_ACTION_COUNT),
        num_agents=1,
        action_names=bitworld_action_names(),
    )
