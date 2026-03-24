from __future__ import annotations

from typing import Any

from external_envs.popgym.cartpole import (
    OWNED_POPGYM_CARTPOLE_ENV_IDS,
    is_owned_cartpole_env,
    is_owned_popgym_cartpole_env,
)
from external_envs.popgym.discrete import POPGYM_DISCRETE_SPECS, is_supported_popgym_env
from external_envs.popgym.puffer_env import PopgymPufferEnv

UNSUPPORTED_CONTINUOUS_POPGYM_ENV_IDS = (
    "popgym-NoisyPositionOnlyPendulumEasy-v0",
    "popgym-NoisyPositionOnlyPendulumMedium-v0",
    "popgym-NoisyPositionOnlyPendulumHard-v0",
    "popgym-PositionOnlyPendulumEasy-v0",
    "popgym-PositionOnlyPendulumMedium-v0",
    "popgym-PositionOnlyPendulumHard-v0",
)

OWNED_POPGYM_ENV_IDS = tuple(sorted((*OWNED_POPGYM_CARTPOLE_ENV_IDS, *POPGYM_DISCRETE_SPECS.keys())))
ALL_POPGYM_ENV_IDS = tuple(sorted((*OWNED_POPGYM_ENV_IDS, *UNSUPPORTED_CONTINUOUS_POPGYM_ENV_IDS)))


def is_owned_popgym_env(env_id: str) -> bool:
    return is_supported_popgym_env(env_id) or is_owned_popgym_cartpole_env(env_id)


def list_popgym_env_ids(*, include_unsupported: bool = True) -> tuple[str, ...]:
    return ALL_POPGYM_ENV_IDS if include_unsupported else OWNED_POPGYM_ENV_IDS


def unsupported_reason_for_popgym_env(env_id: str) -> str | None:
    if env_id in UNSUPPORTED_CONTINUOUS_POPGYM_ENV_IDS:
        return "unsupported action space Box in current external trainer"
    return None


def make_popgym_puffer_env(
    *,
    env_id: str,
    num_envs: int,
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
    count_recall_fix_action_space: bool = False,
    count_recall_error_clamp: float | None = None,
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> PopgymPufferEnv:
    if not is_owned_popgym_env(env_id):
        raise ValueError(f"Unsupported native POPGym env_id={env_id!r}")
    return PopgymPufferEnv(
        env_id=env_id,
        num_envs=num_envs,
        antialias=antialias,
        previous_action=previous_action,
        discrete_action=discrete_action,
        count_recall_fix_action_space=count_recall_fix_action_space,
        count_recall_error_clamp=count_recall_error_clamp,
        buf=buf,
        seed=seed,
    )


def make_cartpole_puffer_env(
    *,
    num_envs: int,
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> PopgymPufferEnv:
    env_id = "CartPole-v1"
    if not is_owned_cartpole_env(env_id):
        raise ValueError(f"Unsupported native CartPole env_id={env_id!r}")
    return PopgymPufferEnv(env_id=env_id, num_envs=num_envs, buf=buf, seed=seed)
