from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import pufferlib.spaces as spaces

_DISCRETE = spaces.Discrete[0]
_MULTI_DISCRETE = spaces.MultiDiscrete[0]


def _deck_suits(num_decks: int) -> np.ndarray:
    return np.tile(np.tile(np.arange(4, dtype=np.int64), 13), num_decks)


def _deck_ranks(num_decks: int) -> np.ndarray:
    return np.tile(np.repeat(np.arange(13, dtype=np.int64), 4), num_decks)


def _deck_colors(num_decks: int) -> np.ndarray:
    return np.tile(np.arange(2, dtype=np.int64), 26 * num_decks)


def _deck_values(num_decks: int, deck_type: str) -> np.ndarray:
    if deck_type == "colors":
        return _deck_colors(num_decks)
    if deck_type == "suits":
        return _deck_suits(num_decks)
    if deck_type == "ranks":
        return _deck_ranks(num_decks)
    raise ValueError(f"Unsupported deck_type={deck_type!r}")


def _shuffled_order(num_cards: int, rng: np.random.Generator) -> np.ndarray:
    order = np.arange(num_cards, dtype=np.int64)
    rng.shuffle(order)
    return order


def _deal_sequence(values: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    order = _shuffled_order(values.size, rng)
    return np.asarray(values[order[::-1]], dtype=np.int64)


def _position_sequence(values: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    order = _shuffled_order(values.size, rng)
    return np.asarray(values[order], dtype=np.int64)


@dataclass(frozen=True)
class PopgymDiscreteSpec:
    kind: str
    num_decks: int = 1
    deck_type: str = "colors"
    board_size: int = 0
    ship_sizes: tuple[int, ...] = ()
    dims: tuple[int, int] = (0, 0)
    num_mines: int = 0
    num_bandits: int = 0
    episode_length: int = 0
    k: int = 0


POPGYM_DISCRETE_SPECS: dict[str, PopgymDiscreteSpec] = {
    "popgym-AutoencodeEasy-v0": PopgymDiscreteSpec(kind="autoencode", num_decks=1),
    "popgym-AutoencodeMedium-v0": PopgymDiscreteSpec(kind="autoencode", num_decks=2),
    "popgym-AutoencodeHard-v0": PopgymDiscreteSpec(kind="autoencode", num_decks=3),
    "popgym-BattleshipEasy-v0": PopgymDiscreteSpec(kind="battleship", board_size=8, ship_sizes=(2, 3, 3, 4)),
    "popgym-BattleshipMedium-v0": PopgymDiscreteSpec(kind="battleship", board_size=10, ship_sizes=(2, 3, 3, 4)),
    "popgym-BattleshipHard-v0": PopgymDiscreteSpec(kind="battleship", board_size=12, ship_sizes=(2, 3, 3, 4)),
    "popgym-ConcentrationEasy-v0": PopgymDiscreteSpec(kind="concentration", num_decks=1, deck_type="colors"),
    "popgym-ConcentrationMedium-v0": PopgymDiscreteSpec(kind="concentration", num_decks=2, deck_type="colors"),
    "popgym-ConcentrationHard-v0": PopgymDiscreteSpec(kind="concentration", num_decks=1, deck_type="ranks"),
    "popgym-CountRecallEasy-v0": PopgymDiscreteSpec(kind="count_recall", num_decks=1, deck_type="colors"),
    "popgym-CountRecallMedium-v0": PopgymDiscreteSpec(kind="count_recall", num_decks=2, deck_type="suits"),
    "popgym-CountRecallHard-v0": PopgymDiscreteSpec(kind="count_recall", num_decks=4, deck_type="ranks"),
    "popgym-HigherLowerEasy-v0": PopgymDiscreteSpec(kind="higher_lower", num_decks=1),
    "popgym-HigherLowerMedium-v0": PopgymDiscreteSpec(kind="higher_lower", num_decks=2),
    "popgym-HigherLowerHard-v0": PopgymDiscreteSpec(kind="higher_lower", num_decks=3),
    "popgym-MineSweeperEasy-v0": PopgymDiscreteSpec(kind="minesweeper", dims=(4, 4), num_mines=2),
    "popgym-MineSweeperMedium-v0": PopgymDiscreteSpec(kind="minesweeper", dims=(6, 6), num_mines=6),
    "popgym-MineSweeperHard-v0": PopgymDiscreteSpec(kind="minesweeper", dims=(8, 8), num_mines=10),
    "popgym-MultiarmedBanditEasy-v0": PopgymDiscreteSpec(kind="multiarmed_bandit", num_bandits=10, episode_length=200),
    "popgym-MultiarmedBanditMedium-v0": PopgymDiscreteSpec(
        kind="multiarmed_bandit", num_bandits=20, episode_length=400
    ),
    "popgym-MultiarmedBanditHard-v0": PopgymDiscreteSpec(kind="multiarmed_bandit", num_bandits=30, episode_length=600),
    "popgym-RepeatFirstEasy-v0": PopgymDiscreteSpec(kind="repeat_first", num_decks=1),
    "popgym-RepeatFirstMedium-v0": PopgymDiscreteSpec(kind="repeat_first", num_decks=8),
    "popgym-RepeatFirstHard-v0": PopgymDiscreteSpec(kind="repeat_first", num_decks=16),
    "popgym-RepeatPreviousEasy-v0": PopgymDiscreteSpec(kind="repeat_previous", num_decks=1, k=4),
    "popgym-RepeatPreviousMedium-v0": PopgymDiscreteSpec(kind="repeat_previous", num_decks=2, k=32),
    "popgym-RepeatPreviousHard-v0": PopgymDiscreteSpec(kind="repeat_previous", num_decks=3, k=64),
}


class _TaskBase:
    def __init__(
        self,
        *,
        num_envs: int,
        seed: int,
        observation_space: spaces.Space,
        action_space: spaces.Space,
    ) -> None:
        self._num_envs = int(num_envs)
        self.observation_space = observation_space
        self.action_space = action_space
        self._seed = int(seed)
        self._rngs: list[np.random.Generator] = []
        self.reseed(seed)

    def reseed(self, seed: int) -> None:
        self._seed = int(seed)
        self._rngs = [np.random.default_rng(self._seed + slot) for slot in range(self._num_envs)]


class AutoencodeTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_decks: int) -> None:
        self._draws = np.zeros((num_envs, 52 * num_decks), dtype=np.int64)
        self._memory_len = np.zeros(num_envs, dtype=np.int32)
        self._mode = np.ones(num_envs, dtype=np.int64)
        self._num_cards = 52 * num_decks
        self._reward_scale = np.float32(1.0 / self._num_cards)
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_MULTI_DISCRETE(np.asarray([2, 4], dtype=np.int64)),
            action_space=_DISCRETE(4),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros((slot_ids.size, 2), dtype=np.int64)
        suits = _deck_suits(self._num_cards // 52)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._draws[slot_id] = _deal_sequence(suits, self._rngs[slot_id])
            self._memory_len[slot_id] = 1
            self._mode[slot_id] = 1
            observations[local_idx] = np.asarray([1, self._draws[slot_id, 0]], dtype=np.int64)
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros((slot_ids.size, 2), dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            if self._mode[slot_id] == 1:
                card_idx = self._memory_len[slot_id]
                self._memory_len[slot_id] += 1
                if self._memory_len[slot_id] == self._num_cards:
                    self._mode[slot_id] = 0
                observations[local_idx] = np.asarray(
                    [self._mode[slot_id], self._draws[slot_id, card_idx]],
                    dtype=np.int64,
                )
                continue

            terminals[local_idx] = self._memory_len[slot_id] == 1
            correct_card = int(self._draws[slot_id, self._memory_len[slot_id] - 1])
            self._memory_len[slot_id] -= 1
            rewards[local_idx] = self._reward_scale if int(actions[local_idx]) == correct_card else -self._reward_scale

        return observations, rewards, terminals, truncations


class BattleshipTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, board_size: int, ship_sizes: tuple[int, ...]) -> None:
        self._board_size = int(board_size)
        self._ship_sizes = tuple(int(size) for size in ship_sizes)
        self._needed_hits = int(sum(self._ship_sizes))
        self._max_episode_length = self._board_size**2
        self._board = np.zeros((num_envs, self._board_size, self._board_size), dtype=np.int8)
        self._guesses = np.zeros_like(self._board)
        self._hits = np.zeros(num_envs, dtype=np.int32)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(2),
            action_space=_MULTI_DISCRETE(np.asarray([self._board_size, self._board_size], dtype=np.int64)),
        )

    def _place_ship(self, *, slot_id: int, ship_size: int) -> None:
        board = self._board[slot_id]
        rng = self._rngs[slot_id]
        while True:
            idx_start = rng.integers(self._board_size, size=2)
            direction = rng.integers(2, size=2)
            idx_end = idx_start.copy()
            idx_end[direction[0]] = idx_start[direction[0]] + (-1) ** direction[1] * (ship_size - 1)
            if np.any(idx_end < 0) or np.any(idx_end >= self._board_size):
                continue
            start = np.minimum(idx_start, idx_end)
            end = np.maximum(idx_start, idx_end)
            if np.sum(board[start[0] : end[0] + 1, start[1] : end[1] + 1]) != 0:
                continue
            board[start[0] : end[0] + 1, start[1] : end[1] + 1] = 1
            return

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        for slot_id in slot_ids.tolist():
            self._board[slot_id] = 0
            self._guesses[slot_id] = 0
            for ship_size in self._ship_sizes:
                self._place_ship(slot_id=slot_id, ship_size=ship_size)
            self._hits[slot_id] = 0
            self._steps[slot_id] = 0
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)
        miss_reward = np.float32(-1.0 / float(self._max_episode_length - self._needed_hits))
        hit_reward = np.float32(1.0 / float(self._needed_hits))

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            row = int(actions[local_idx, 0])
            col = int(actions[local_idx, 1])
            is_ship = bool(self._board[slot_id, row, col])
            guessed_before = bool(self._guesses[slot_id, row, col])
            self._guesses[slot_id, row, col] = 1
            hit = is_ship and not guessed_before
            if hit:
                self._hits[slot_id] += 1

            self._steps[slot_id] += 1
            truncations[local_idx] = self._steps[slot_id] >= self._max_episode_length
            terminals[local_idx] = self._hits[slot_id] == self._needed_hits
            observations[local_idx] = int(hit)
            rewards[local_idx] = hit_reward if hit else miss_reward

        return observations, rewards, terminals, truncations


class ConcentrationTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_decks: int, deck_type: str) -> None:
        self._cards = _deck_values(num_decks, deck_type)
        self._num_cards = int(self._cards.size)
        self._card_values = len(np.unique(self._cards))
        self._facedown_card = self._card_values
        self._episode_length = int(math.ceil(2 * self._num_cards - (self._num_cards / (2 * self._num_cards - 1))))
        self._success_reward_scale = np.float32(1.0 / float(self._num_cards // 2))
        self._failure_reward_scale = np.float32(-1.0 / float(self._episode_length))
        self._state = np.zeros((num_envs, self._num_cards), dtype=np.int64)
        self._face_up = np.zeros((num_envs, self._num_cards), dtype=bool)
        self._in_play = np.full((num_envs, 2), -1, dtype=np.int64)
        self._in_play_count = np.zeros(num_envs, dtype=np.int8)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_MULTI_DISCRETE(np.full(self._num_cards, self._facedown_card + 1, dtype=np.int64)),
            action_space=_DISCRETE(self._num_cards),
        )

    def _get_obs(self, slot_id: int) -> np.ndarray:
        obs = np.full(self._num_cards, self._facedown_card, dtype=np.int64)
        visible = self._face_up[slot_id]
        obs[visible] = self._state[slot_id, visible]
        count = int(self._in_play_count[slot_id])
        if count:
            in_play_idx = self._in_play[slot_id, :count]
            obs[in_play_idx] = self._state[slot_id, in_play_idx]
        return obs

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros((slot_ids.size, self._num_cards), dtype=np.int64)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._state[slot_id] = _position_sequence(self._cards, self._rngs[slot_id])
            self._face_up[slot_id] = False
            self._in_play[slot_id] = -1
            self._in_play_count[slot_id] = 0
            self._steps[slot_id] = 0
            observations[local_idx] = self._get_obs(slot_id)
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros((slot_ids.size, self._num_cards), dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            truncations[local_idx] = self._steps[slot_id] >= self._episode_length - 1

            count = int(self._in_play_count[slot_id])
            self._in_play[slot_id, count] = int(actions[local_idx])
            self._in_play_count[slot_id] += 1
            count = int(self._in_play_count[slot_id])
            observations[local_idx] = self._get_obs(slot_id)

            trying_card_already_up = False
            for idx in self._in_play[slot_id, :count]:
                if self._face_up[slot_id, idx]:
                    trying_card_already_up = True
                    break

            if trying_card_already_up:
                rewards[local_idx] = self._failure_reward_scale * count
                self._in_play[slot_id] = -1
                self._in_play_count[slot_id] = 0
            elif count == 2:
                first_idx = int(self._in_play[slot_id, 0])
                second_idx = int(self._in_play[slot_id, 1])
                cards_match = self._state[slot_id, first_idx] == self._state[slot_id, second_idx]
                if cards_match and first_idx != second_idx:
                    rewards[local_idx] = self._success_reward_scale
                    self._face_up[slot_id, first_idx] = True
                    self._face_up[slot_id, second_idx] = True
                    terminals[local_idx] = bool(np.all(self._face_up[slot_id]))
                else:
                    rewards[local_idx] = 2.0 * self._failure_reward_scale
                self._in_play[slot_id] = -1
                self._in_play_count[slot_id] = 0

            self._steps[slot_id] += 1

        return observations, rewards, terminals, truncations


class CountRecallTask(_TaskBase):
    def __init__(
        self,
        *,
        num_envs: int,
        seed: int,
        num_decks: int,
        deck_type: str,
        action_space_fix: bool,
        error_clamp: float | None,
    ) -> None:
        self._values = _deck_values(num_decks, deck_type)
        self._num_cards = int(self._values.size)
        self._num_distinct_cards = int(len(np.unique(self._values)))
        self._max_card_count = int(self._num_cards / self._num_distinct_cards)
        self._reward_scale = np.float32(1.0 / float(self._num_cards - 1))
        self._action_space_fix = bool(action_space_fix)
        self._error_clamp = error_clamp

        self._value_draws = np.zeros((num_envs, self._num_cards), dtype=np.int64)
        self._query_draws = np.zeros_like(self._value_draws)
        self._next_idx = np.zeros(num_envs, dtype=np.int32)
        self._counts = np.zeros((num_envs, self._num_distinct_cards), dtype=np.int64)
        self._query_counts = np.zeros_like(self._counts)
        self._current_value = np.zeros(num_envs, dtype=np.int64)
        self._current_query = np.zeros(num_envs, dtype=np.int64)

        action_n = self._max_card_count + 1 if self._action_space_fix else self._max_card_count
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_MULTI_DISCRETE(
                np.asarray([self._num_distinct_cards, self._num_distinct_cards], dtype=np.int64)
            ),
            action_space=_DISCRETE(action_n),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros((slot_ids.size, 2), dtype=np.int64)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._value_draws[slot_id] = _deal_sequence(self._values, self._rngs[slot_id])
            self._query_draws[slot_id] = _deal_sequence(self._values, self._rngs[slot_id])
            self._counts[slot_id] = 0
            self._query_counts[slot_id] = 0
            self._next_idx[slot_id] = 1
            value = int(self._value_draws[slot_id, 0])
            query = int(self._query_draws[slot_id, 0])
            self._current_value[slot_id] = value
            self._current_query[slot_id] = query
            self._counts[slot_id, value] += 1
            self._query_counts[slot_id, query] += 1
            observations[local_idx] = np.asarray([value, query], dtype=np.int64)
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros((slot_ids.size, 2), dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            prev_query = int(self._current_query[slot_id])
            prev_count = int(self._counts[slot_id, prev_query])
            next_idx = int(self._next_idx[slot_id])
            value = int(self._value_draws[slot_id, next_idx])
            query = int(self._query_draws[slot_id, next_idx])
            self._next_idx[slot_id] += 1
            self._current_value[slot_id] = value
            self._current_query[slot_id] = query
            self._counts[slot_id, value] += 1
            self._query_counts[slot_id, query] += 1
            observations[local_idx] = np.asarray([value, query], dtype=np.int64)
            action = int(actions[local_idx])
            if self._error_clamp is None:
                rewards[local_idx] = self._reward_scale if action == prev_count else -self._reward_scale
            else:
                error = abs(action - prev_count)
                clipped_error = min(float(error), float(self._error_clamp))
                rewards[local_idx] = np.float32(
                    (1.0 - (2.0 * clipped_error / float(self._error_clamp))) * float(self._reward_scale)
                )
            terminals[local_idx] = self._next_idx[slot_id] == self._num_cards

        return observations, rewards, terminals, truncations


class HigherLowerTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_decks: int) -> None:
        self._draws = np.zeros((num_envs, 52 * num_decks), dtype=np.int64)
        self._next_idx = np.zeros(num_envs, dtype=np.int32)
        self._current = np.zeros(num_envs, dtype=np.int64)
        self._deck_size = 52 * num_decks
        self._reward_scale = np.float32(1.0 / float(self._deck_size))
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(13),
            action_space=_DISCRETE(2),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        ranks = _deck_ranks(self._deck_size // 52)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._draws[slot_id] = _deal_sequence(ranks, self._rngs[slot_id])
            self._next_idx[slot_id] = 1
            self._current[slot_id] = self._draws[slot_id, 0]
            observations[local_idx] = self._current[slot_id]
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            terminals[local_idx] = self._next_idx[slot_id] >= self._deck_size - 1
            current_value = int(self._current[slot_id])
            next_value = int(self._draws[slot_id, self._next_idx[slot_id]])
            self._next_idx[slot_id] += 1
            self._current[slot_id] = next_value
            observations[local_idx] = next_value
            if next_value == current_value:
                continue
            guessed_higher = int(actions[local_idx]) == 0
            rewards[local_idx] = (
                self._reward_scale if (next_value > current_value) == guessed_higher else -self._reward_scale
            )

        return observations, rewards, terminals, truncations


class MineSweeperTask(_TaskBase):
    _CLEAR = np.int8(0)
    _MINE = np.int8(1)
    _VIEWED = np.int8(2)

    def __init__(self, *, num_envs: int, seed: int, dims: tuple[int, int], num_mines: int) -> None:
        self._dims = tuple(int(dim) for dim in dims)
        self._num_mines = int(num_mines)
        self._max_episode_length = int(np.prod(self._dims) - self._num_mines)
        self._success_reward_scale = np.float32(1.0 / float(self._max_episode_length))
        self._fail_reward_scale = np.float32(-0.5 - self._success_reward_scale)
        self._bad_action_reward_scale = np.float32(-0.5 / float(self._max_episode_length - 2))
        self._hidden_grid = np.zeros((num_envs, *self._dims), dtype=np.int8)
        self._neighbor_grid = np.zeros_like(self._hidden_grid)
        self._timesteps = np.zeros(num_envs, dtype=np.int32)
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(min(self._num_mines + 1, 10)),
            action_space=_MULTI_DISCRETE(np.asarray(self._dims, dtype=np.int64)),
        )

    def _build_neighbor_grid(self, slot_id: int) -> None:
        mine_grid = (self._hidden_grid[slot_id] == self._MINE).astype(np.int8)
        src = np.pad(mine_grid, [(1, 1), (1, 1)], constant_values=0)
        out = np.zeros(self._dims, dtype=np.int8)
        for shift_i in (-1, 0, 1):
            for shift_j in (-1, 0, 1):
                out += np.roll(np.roll(src, shift_i, axis=0), shift_j, axis=1)[1:-1, 1:-1]
        self._neighbor_grid[slot_id] = out

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        flat_indices = np.arange(int(np.prod(self._dims)))
        for slot_id in slot_ids.tolist():
            self._hidden_grid[slot_id] = self._CLEAR
            mine_indices = self._rngs[slot_id].choice(flat_indices, size=self._num_mines, replace=False)
            self._hidden_grid[slot_id].ravel()[mine_indices] = self._MINE
            self._build_neighbor_grid(slot_id)
            self._timesteps[slot_id] = 0
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            row = int(actions[local_idx, 0])
            col = int(actions[local_idx, 1])
            square = self._hidden_grid[slot_id, row, col]
            if square == self._MINE:
                terminals[local_idx] = True
                rewards[local_idx] = self._fail_reward_scale
            elif square == self._VIEWED:
                rewards[local_idx] = self._bad_action_reward_scale
            else:
                self._hidden_grid[slot_id, row, col] = self._VIEWED
                rewards[local_idx] = self._success_reward_scale

            truncations[local_idx] = self._timesteps[slot_id] == self._max_episode_length
            terminals[local_idx] = terminals[local_idx] or bool(np.all(self._hidden_grid[slot_id] != self._CLEAR))
            observations[local_idx] = int(self._neighbor_grid[slot_id, row, col])
            self._timesteps[slot_id] += 1

        return observations, rewards, terminals, truncations


class MultiarmedBanditTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_bandits: int, episode_length: int) -> None:
        self._bandits = np.zeros((num_envs, num_bandits), dtype=np.float32)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        self._episode_length = int(episode_length)
        self._reward_scale = np.float32(1.0 / float(self._episode_length))
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(2),
            action_space=_DISCRETE(int(num_bandits)),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        for slot_id in slot_ids.tolist():
            self._bandits[slot_id] = self._rngs[slot_id].random(self._bandits.shape[1], dtype=np.float32)
            self._steps[slot_id] = 0
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            action = int(actions[local_idx])
            observations[local_idx] = int(self._rngs[slot_id].random() < self._bandits[slot_id, action])
            rewards[local_idx] = self._reward_scale if observations[local_idx] else -self._reward_scale
            truncations[local_idx] = self._steps[slot_id] >= self._episode_length - 1
            self._steps[slot_id] += 1

        return observations, rewards, terminals, truncations


class RepeatFirstTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_decks: int) -> None:
        self._num_cards = 52 * num_decks
        self._draws = np.zeros((num_envs, self._num_cards), dtype=np.int64)
        self._next_idx = np.zeros(num_envs, dtype=np.int32)
        self._target = np.zeros(num_envs, dtype=np.int64)
        self._reward_scale = np.float32(1.0 / float(self._num_cards - 1))
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(4),
            action_space=_DISCRETE(4),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        suits = _deck_suits(self._num_cards // 52)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._draws[slot_id] = _deal_sequence(suits, self._rngs[slot_id])
            self._next_idx[slot_id] = 1
            self._target[slot_id] = self._draws[slot_id, 0]
            observations[local_idx] = self._target[slot_id]
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            rewards[local_idx] = (
                self._reward_scale if int(actions[local_idx]) == int(self._target[slot_id]) else -self._reward_scale
            )
            terminals[local_idx] = self._next_idx[slot_id] >= self._num_cards - 1
            observations[local_idx] = self._draws[slot_id, self._next_idx[slot_id]]
            self._next_idx[slot_id] += 1

        return observations, rewards, terminals, truncations


class RepeatPreviousTask(_TaskBase):
    def __init__(self, *, num_envs: int, seed: int, num_decks: int, k: int) -> None:
        self._num_cards = 52 * num_decks
        self._k = int(k)
        self._draws = np.zeros((num_envs, self._num_cards), dtype=np.int64)
        self._next_idx = np.zeros(num_envs, dtype=np.int32)
        self._reward_scale = np.float32(1.0 / float(self._num_cards - self._k))
        super().__init__(
            num_envs=num_envs,
            seed=seed,
            observation_space=_DISCRETE(4),
            action_space=_DISCRETE(4),
        )

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        suits = _deck_suits(self._num_cards // 52)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            self._draws[slot_id] = _deal_sequence(suits, self._rngs[slot_id])
            self._next_idx[slot_id] = 1
            observations[local_idx] = self._draws[slot_id, 0]
        return observations

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        observations = np.zeros(slot_ids.size, dtype=np.int64)
        rewards = np.zeros(slot_ids.size, dtype=np.float32)
        terminals = np.zeros(slot_ids.size, dtype=bool)
        truncations = np.zeros(slot_ids.size, dtype=bool)

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            terminals[local_idx] = self._next_idx[slot_id] >= self._num_cards - 1
            if self._next_idx[slot_id] >= self._k:
                target = int(self._draws[slot_id, self._next_idx[slot_id] - self._k])
                rewards[local_idx] = self._reward_scale if int(actions[local_idx]) == target else -self._reward_scale
            observations[local_idx] = self._draws[slot_id, self._next_idx[slot_id]]
            self._next_idx[slot_id] += 1

        return observations, rewards, terminals, truncations


def is_supported_popgym_env(env_id: str) -> bool:
    return env_id in POPGYM_DISCRETE_SPECS


def make_popgym_task(
    *,
    env_id: str,
    num_envs: int,
    seed: int,
    count_recall_fix_action_space: bool,
    count_recall_error_clamp: float | None,
) -> _TaskBase:
    spec = POPGYM_DISCRETE_SPECS[env_id]
    if spec.kind == "autoencode":
        return AutoencodeTask(num_envs=num_envs, seed=seed, num_decks=spec.num_decks)
    if spec.kind == "battleship":
        return BattleshipTask(num_envs=num_envs, seed=seed, board_size=spec.board_size, ship_sizes=spec.ship_sizes)
    if spec.kind == "concentration":
        return ConcentrationTask(num_envs=num_envs, seed=seed, num_decks=spec.num_decks, deck_type=spec.deck_type)
    if spec.kind == "count_recall":
        return CountRecallTask(
            num_envs=num_envs,
            seed=seed,
            num_decks=spec.num_decks,
            deck_type=spec.deck_type,
            action_space_fix=count_recall_fix_action_space,
            error_clamp=count_recall_error_clamp,
        )
    if spec.kind == "higher_lower":
        return HigherLowerTask(num_envs=num_envs, seed=seed, num_decks=spec.num_decks)
    if spec.kind == "minesweeper":
        return MineSweeperTask(num_envs=num_envs, seed=seed, dims=spec.dims, num_mines=spec.num_mines)
    if spec.kind == "multiarmed_bandit":
        return MultiarmedBanditTask(
            num_envs=num_envs,
            seed=seed,
            num_bandits=spec.num_bandits,
            episode_length=spec.episode_length,
        )
    if spec.kind == "repeat_first":
        return RepeatFirstTask(num_envs=num_envs, seed=seed, num_decks=spec.num_decks)
    if spec.kind == "repeat_previous":
        return RepeatPreviousTask(num_envs=num_envs, seed=seed, num_decks=spec.num_decks, k=spec.k)
    raise ValueError(f"Unsupported POPGym spec kind={spec.kind!r}")
