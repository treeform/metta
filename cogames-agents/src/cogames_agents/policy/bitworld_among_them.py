"""Screen-space scripted policies for BitWorld Among Them."""

from __future__ import annotations

import numpy as np

from mettagrid.bitworld import (
    BITWORLD_ACTION_COUNT,
    BITWORLD_ACTION_NAMES,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    bitworld_action_index,
    encode_buttons,
)
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation

TASK_RADAR_COLOR = 8
CENTER_X = SCREEN_WIDTH // 2
CENTER_Y = SCREEN_HEIGHT // 2
RADAR_MARGIN = 2
STEER_DEADBAND = 5
ACTION_PERIOD = 24
ACTION_WINDOW = 3
SCOUT_PATTERN_TICKS = 36


def _action_index(*buttons: str) -> int:
    return bitworld_action_index(encode_buttons(buttons))


NOOP_ACTION = _action_index()
A_ACTION = _action_index("a")
LEFT_ACTION = _action_index("left")
RIGHT_ACTION = _action_index("right")
UP_ACTION = _action_index("up")
DOWN_ACTION = _action_index("down")
LEFT_A_ACTION = _action_index("left", "a")
RIGHT_A_ACTION = _action_index("right", "a")
UP_A_ACTION = _action_index("up", "a")
DOWN_A_ACTION = _action_index("down", "a")


class _BitWorldAmongThemScoutAgentPolicy(AgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, parent: "BitWorldAmongThemScoutPolicy"):
        super().__init__(policy_env_info)
        self._parent = parent

    def step(self, obs: AgentObservation) -> Action:
        del obs
        return Action(name=self._policy_env_info.action_names[A_ACTION])


class BitWorldAmongThemScoutPolicy(MultiAgentPolicy):
    """A lightweight Among Them pixel bot inspired by ``nottoodumb.nim``.

    The Nim reference keeps a full map lock and A* path. This policy keeps the
    same submit-friendly contract but uses only the live pixel frame: chase the
    yellow task radar on the screen edge, periodically press action near goals,
    and fall back to a deterministic patrol when no task signal is visible.
    """

    short_names = ["bitworld_among_them_scout"]

    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cpu", *, seed: int = 0):
        super().__init__(policy_env_info, device=device)
        if tuple(policy_env_info.action_names) != BITWORLD_ACTION_NAMES:
            raise ValueError(
                f"BitWorld Among Them scout requires the {BITWORLD_ACTION_COUNT}-action BitWorld action space"
            )
        self._seed = int(seed)
        self._ticks = np.zeros(0, dtype=np.int64)

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        del agent_id
        return _BitWorldAmongThemScoutAgentPolicy(self._policy_env_info, self)

    def step_batch(self, raw_observations: np.ndarray, raw_actions: np.ndarray) -> None:
        frames = self._latest_frames(raw_observations)
        self._resize_state(frames.shape[0])
        for row, frame in enumerate(frames):
            tick = int(self._ticks[row])
            raw_actions[row] = self._choose_action(frame, tick, row)
        self._ticks += 1

    def _resize_state(self, batch_size: int) -> None:
        if self._ticks.shape[0] == batch_size:
            return
        resized = np.zeros(batch_size, dtype=np.int64)
        preserved = min(batch_size, self._ticks.shape[0])
        resized[:preserved] = self._ticks[:preserved]
        self._ticks = resized

    def _latest_frames(self, observations: np.ndarray) -> np.ndarray:
        if observations.ndim == 4:
            return observations[:, -1, :, :]
        if observations.ndim == 3:
            return observations
        if observations.ndim == 2:
            return self._unpack_packed_frames(observations)
        raise ValueError(f"Expected BitWorld observations with 2, 3, or 4 dimensions, got {observations.ndim}")

    def _unpack_packed_frames(self, observations: np.ndarray) -> np.ndarray:
        flat = observations.astype(np.uint8, copy=False)
        pixels = np.empty((flat.shape[0], flat.shape[1] * 2), dtype=np.uint8)
        pixels[:, 0::2] = flat & 0x0F
        pixels[:, 1::2] = flat >> 4
        return pixels.reshape(flat.shape[0], SCREEN_HEIGHT, SCREEN_WIDTH)

    def _choose_action(self, frame: np.ndarray, tick: int, row: int) -> int:
        action = self._radar_action(frame)
        if action == NOOP_ACTION:
            action = self._patrol_action(tick, row)
        if self._should_press_action(frame, tick):
            return self._with_action_button(action)
        return action

    def _radar_action(self, frame: np.ndarray) -> int:
        task_pixels = frame == TASK_RADAR_COLOR
        periphery = np.zeros_like(task_pixels)
        periphery[:RADAR_MARGIN, :] = True
        periphery[-RADAR_MARGIN:, :] = True
        periphery[:, :RADAR_MARGIN] = True
        periphery[:, -RADAR_MARGIN:] = True
        ys, xs = np.nonzero(task_pixels & periphery)
        if xs.size == 0:
            return NOOP_ACTION

        target_x = int(np.mean(xs))
        target_y = int(np.mean(ys))
        dx = target_x - CENTER_X
        dy = target_y - CENTER_Y
        if abs(dx) >= abs(dy):
            if dx < -STEER_DEADBAND:
                return LEFT_ACTION
            if dx > STEER_DEADBAND:
                return RIGHT_ACTION
        if dy < -STEER_DEADBAND:
            return UP_ACTION
        if dy > STEER_DEADBAND:
            return DOWN_ACTION
        return A_ACTION

    def _patrol_action(self, tick: int, row: int) -> int:
        phase = ((tick + self._seed + row * 7) // SCOUT_PATTERN_TICKS) % 4
        return (RIGHT_ACTION, DOWN_ACTION, LEFT_ACTION, UP_ACTION)[phase]

    def _should_press_action(self, frame: np.ndarray, tick: int) -> bool:
        if tick % ACTION_PERIOD < ACTION_WINDOW:
            return True
        center = frame[CENTER_Y - 8 : CENTER_Y + 9, CENTER_X - 8 : CENTER_X + 9]
        return int(np.count_nonzero(center == TASK_RADAR_COLOR)) >= 4

    def _with_action_button(self, action: int) -> int:
        if action == NOOP_ACTION:
            return A_ACTION
        if action == LEFT_ACTION:
            return LEFT_A_ACTION
        if action == RIGHT_ACTION:
            return RIGHT_A_ACTION
        if action == UP_ACTION:
            return UP_A_ACTION
        if action == DOWN_ACTION:
            return DOWN_A_ACTION
        return action


__all__ = ["BitWorldAmongThemScoutPolicy"]
