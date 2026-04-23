"""Puzzle data loading and utilities for riddles and combination locks."""

import json
import random
from pathlib import Path

from pydantic import BaseModel


class Riddle(BaseModel):
    """A riddle with its text and accepted answers."""

    riddle: str
    accept: list[str]


class ComboLock(BaseModel):
    """A combination lock puzzle with constraints and answer."""

    constraints: list[str]
    answer: str


def _get_data_dir() -> Path:
    """Get the data directory path."""
    return Path(__file__).parent.parent / "data"


def load_riddles() -> list[Riddle]:
    """Load all riddles from data/riddles.json.

    Returns:
        List of Riddle objects.
    """
    data_file = _get_data_dir() / "riddles.json"
    with open(data_file) as f:
        data = json.load(f)
    return [Riddle(**item) for item in data]


def load_combo_locks() -> list[ComboLock]:
    """Load all combo lock puzzles from data/combo_locks.json.

    Returns:
        List of ComboLock objects.
    """
    data_file = _get_data_dir() / "combo_locks.json"
    with open(data_file) as f:
        data = json.load(f)
    return [ComboLock(**item) for item in data]


def check_riddle_answer(answer: str, accept: list[str]) -> bool:
    """Check if an answer matches any of the accepted answers.

    Comparison is case-insensitive and whitespace-stripped.

    Args:
        answer: The user's answer.
        accept: List of accepted answers.

    Returns:
        True if answer matches any accepted answer, False otherwise.
    """
    normalized_answer = answer.strip().lower()
    return any(normalized_answer == accepted.strip().lower() for accepted in accept)


def pick_riddles(rng: random.Random, count: int = 2) -> list[Riddle]:
    """Pick random riddles without replacement.

    Args:
        rng: Random number generator.
        count: Number of riddles to pick.

    Returns:
        List of randomly selected Riddle objects.
    """
    riddles = load_riddles()
    return rng.sample(riddles, count)


def pick_combo_lock(rng: random.Random) -> ComboLock:
    """Pick a random combo lock puzzle.

    Args:
        rng: Random number generator.

    Returns:
        Randomly selected ComboLock object.
    """
    locks = load_combo_locks()
    return rng.choice(locks)
