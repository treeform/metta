"""Bitworld action helpers and smoke-test policies."""

from __future__ import annotations

from typing import Iterable

import numpy as np

from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation

BUTTON_NAMES: tuple[str, ...] = ("up", "down", "left", "right", "select", "a", "b")
BUTTON_ALIASES: dict[str, str] = {"attack": "a"}
BUTTON_TO_MASK: dict[str, int] = {button: 1 << idx for idx, button in enumerate(BUTTON_NAMES)}
BITWORLD_ACTION_COUNT = 1 << len(BUTTON_NAMES)
PACKED_FRAME_SHAPE = (8192,)
UNPACKED_FRAME_SHAPE = (1, 128, 128)


def normalize_button_name(button: str) -> str:
    return BUTTON_ALIASES.get(button, button)


def encode_buttons(buttons: Iterable[str]) -> int:
    mask = 0
    for button in buttons:
        mask |= BUTTON_TO_MASK[normalize_button_name(button)]
    return mask


def decode_buttons(mask: int) -> tuple[str, ...]:
    if not 0 <= mask < BITWORLD_ACTION_COUNT:
        raise ValueError(f"Bitworld action mask must be in [0, {BITWORLD_ACTION_COUNT}), got {mask}")
    return tuple(button for button in BUTTON_NAMES if mask & BUTTON_TO_MASK[button])


def bitworld_action_name(mask: int) -> str:
    buttons = decode_buttons(mask)
    return "+".join(buttons) if buttons else "noop"


def bitworld_action_names() -> list[str]:
    return [bitworld_action_name(mask) for mask in range(BITWORLD_ACTION_COUNT)]


def dpad_action_masks(*, include_noop: bool = True) -> np.ndarray:
    masks = [BUTTON_TO_MASK[button] for button in ("up", "down", "left", "right")]
    if include_noop:
        masks.insert(0, 0)
    return np.asarray(masks, dtype=np.int32)


class _BitworldActionAgentPolicy(AgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, parent: "_BitworldActionPolicy"):
        super().__init__(policy_env_info)
        self._parent = parent

    def step(self, obs: AgentObservation) -> Action:
        del obs
        return Action(name=bitworld_action_name(self._parent.next_action()))


class _BitworldActionPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cpu", *, seed: int = 0):
        super().__init__(policy_env_info, device=device)
        if len(policy_env_info.action_names) != BITWORLD_ACTION_COUNT:
            raise ValueError(
                f"Bitworld policies require {BITWORLD_ACTION_COUNT} action names, "
                f"got {len(policy_env_info.action_names)}"
            )
        self._rng = np.random.default_rng(seed)

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        del agent_id
        return _BitworldActionAgentPolicy(self._policy_env_info, self)

    def step_batch(self, raw_observations: np.ndarray, raw_actions: np.ndarray) -> None:
        del raw_observations
        raw_actions[...] = self.next_actions(raw_actions.shape)

    def next_action(self) -> int:
        return int(np.asarray(self.next_actions(())).item())

    def next_actions(self, shape: tuple[int, ...]) -> np.ndarray:
        raise NotImplementedError


class BitworldRandomButtonMaskPolicy(_BitworldActionPolicy):
    """Uniformly sample the full 7-button bitmask action space."""

    short_names = ["bitworld_random_button_mask"]

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cpu",
        *,
        seed: int = 0,
        include_noop: bool = True,
    ):
        super().__init__(policy_env_info, device=device, seed=seed)
        self._low = 0 if include_noop else 1

    def next_actions(self, shape: tuple[int, ...]) -> np.ndarray:
        return self._rng.integers(self._low, BITWORLD_ACTION_COUNT, size=shape, dtype=np.int32)


class BitworldRandomDpadPolicy(_BitworldActionPolicy):
    """Uniformly sample noop/up/down/left/right button masks."""

    short_names = ["bitworld_random_dpad"]

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cpu",
        *,
        seed: int = 0,
        include_noop: bool = True,
    ):
        super().__init__(policy_env_info, device=device, seed=seed)
        self._actions = dpad_action_masks(include_noop=include_noop)

    def next_actions(self, shape: tuple[int, ...]) -> np.ndarray:
        indices = self._rng.integers(0, len(self._actions), size=shape)
        return self._actions[indices]


__all__ = [
    "BITWORLD_ACTION_COUNT",
    "BUTTON_NAMES",
    "BUTTON_TO_MASK",
    "PACKED_FRAME_SHAPE",
    "UNPACKED_FRAME_SHAPE",
    "BitworldRandomButtonMaskPolicy",
    "BitworldRandomDpadPolicy",
    "bitworld_action_name",
    "bitworld_action_names",
    "decode_buttons",
    "dpad_action_masks",
    "encode_buttons",
]
