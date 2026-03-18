from __future__ import annotations

from typing import Any

from pufferlib import PufferEnv

from .curriculum import Curriculum


class CurriculumEnv(PufferEnv):
    """Environment wrapper that integrates with a curriculum system.

    This wrapper passes all function calls to the wrapped environment, with special
    handling for reset() and step() methods to integrate with curriculum task management.
    """

    def __init__(
        self,
        env: Any,
        curriculum: Curriculum,
    ):
        """Initialize the curriculum environment wrapper.

        Args:
            env: The environment to wrap
            curriculum: The curriculum system to use for task generation
        """

        assert hasattr(env, "set_mg_config"), "Environment must have set_mg_config method"
        assert hasattr(env, "get_episode_rewards"), "Environment must have get_episode_rewards method"

        # We don't call super().__init__() because this wrapper
        # proxies all calls to the wrapped environment.
        self._env = env
        self._curriculum = curriculum
        self._current_task = self._curriculum.get_task()

        # Stats batching configuration - updating stats too frequently is an SPS hit
        self._stats_update_counter = 0
        self._stats_update_frequency = 50  # Batch stats updates to reduce overhead

        # Pre-compute string prefix for performance
        self._curriculum_stat_prefix = "env_curriculum/"

        # Track first reset to avoid hasattr checks
        self._first_reset_done = False

        # Cache for curriculum stats to avoid recomputation
        self._cached_stats = {}
        self._stats_cache_valid = False

    def _get_config_and_set(self) -> None:
        """Get config from current task and deliver to env."""
        self._env.set_mg_config(self._current_task.config)

    def _transition_task(self, score: float) -> None:
        """Transition curriculum with the given score."""
        self._current_task.complete(score)
        self._curriculum.update_task_performance(self._current_task.task_id, score)

    def _add_curriculum_stats_to_info(self, info_dict: dict) -> None:
        """Add curriculum statistics to info dictionary for logging."""
        # Only update curriculum stats periodically to reduce overhead
        if self._stats_update_counter >= self._stats_update_frequency:
            if not self._stats_cache_valid:
                self._cached_stats = self._curriculum.stats()
                self._stats_cache_valid = True

            # Use pre-computed prefix for better performance
            for key, value in self._cached_stats.items():
                info_dict[self._curriculum_stat_prefix + key] = value
            self._stats_update_counter = 0

    def reset(self, *args, **kwargs):
        """Reset the environment and get a new task from curriculum."""
        self._current_task = self._curriculum.get_task()
        self._get_config_and_set()
        obs, info = self._env.reset(*args, **kwargs)

        # Invalidate stats cache on reset
        self._stats_cache_valid = False

        # Only log curriculum stats on reset if cache is invalid or this is first reset
        if not self._first_reset_done:
            curriculum_stats = self._curriculum.stats()
            for key, value in curriculum_stats.items():
                info[self._curriculum_stat_prefix + key] = value
            self._first_reset_done = True

        return obs, info

    def step(self, *args, **kwargs):
        """Step the environment and handle task completion."""
        obs, rewards, terminals, truncations, infos = self._env.step(*args, **kwargs)

        if terminals.all() or truncations.all():
            score = self._env.get_episode_rewards().mean()
            self._transition_task(score)

            self._current_task = self._curriculum.get_task()
            self._get_config_and_set()

            # Invalidate stats cache when task changes
            self._stats_cache_valid = False

        # Add curriculum stats to info for logging (batched)
        self._stats_update_counter += 1
        if isinstance(infos, dict):
            self._add_curriculum_stats_to_info(infos)
        elif isinstance(infos, list):
            for info in infos:
                if isinstance(info, dict):
                    self._add_curriculum_stats_to_info(info)
                    break

        return obs, rewards, terminals, truncations, infos

    def set_stats_update_frequency(self, frequency: int) -> None:
        """Set the frequency of curriculum stats updates during steps."""
        self._stats_update_frequency = max(1, frequency)
        self._stats_update_counter = 0

    def force_stats_update(self) -> None:
        """Force an immediate update of curriculum stats."""
        self._stats_update_counter = self._stats_update_frequency
        self._stats_cache_valid = False

    def __getattribute__(self, name: str):
        """Intercept all attribute access and delegate to wrapped environment when appropriate."""
        if name in (
            "_env",
            "_curriculum",
            "_current_task",
            "reset",
            "step",
            "_add_curriculum_stats_to_info",
            "_get_config_and_set",
            "_transition_task",
            "_stats_update_counter",
            "_stats_update_frequency",
            "_curriculum_stat_prefix",
            "set_stats_update_frequency",
            "force_stats_update",
            "_cached_stats",
            "_stats_cache_valid",
            "_first_reset_done",
        ):
            return object.__getattribute__(self, name)

        try:
            env = object.__getattribute__(self, "_env")
            return getattr(env, name)
        except AttributeError:
            return object.__getattribute__(self, name)
