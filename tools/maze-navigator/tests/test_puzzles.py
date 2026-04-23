"""Tests for puzzle loading and utilities."""

import random

from app.puzzles import (
    check_riddle_answer,
    load_combo_locks,
    load_riddles,
    pick_combo_lock,
    pick_riddles,
)


def test_load_riddles():
    """Test loading riddles from JSON."""
    riddles = load_riddles()
    assert len(riddles) == 20
    for r in riddles:
        assert r.riddle
        assert len(r.accept) > 0


def test_load_combo_locks():
    """Test loading combo locks from JSON."""
    locks = load_combo_locks()
    assert len(locks) == 10
    for lock in locks:
        assert len(lock.constraints) >= 3
        assert len(lock.answer) == 6
        assert lock.answer.isdigit()


def test_check_riddle_answer_correct():
    """Test that correct answers are accepted."""
    assert check_riddle_answer("map", ["map", "a map"]) is True
    assert check_riddle_answer("A Map", ["map", "a map"]) is True
    assert check_riddle_answer("  map  ", ["map", "a map"]) is True
    assert check_riddle_answer("a map", ["map", "a map"]) is True


def test_check_riddle_answer_incorrect():
    """Test that incorrect answers are rejected."""
    assert check_riddle_answer("globe", ["map", "a map"]) is False
    assert check_riddle_answer("", ["map", "a map"]) is False
    assert check_riddle_answer("world map", ["map", "a map"]) is False


def test_pick_riddles():
    """Test picking random riddles."""
    rng = random.Random(42)
    riddles = pick_riddles(rng, count=5)
    assert len(riddles) == 5
    # Check they are unique
    riddle_texts = [r.riddle for r in riddles]
    assert len(riddle_texts) == len(set(riddle_texts))


def test_pick_combo_lock():
    """Test picking a random combo lock."""
    rng = random.Random(42)
    lock = pick_combo_lock(rng)
    assert len(lock.constraints) >= 3
    assert len(lock.answer) == 6


def test_riddle_coverage():
    """Test that all expected riddle answers are present."""
    riddles = load_riddles()
    all_accepts = []
    for r in riddles:
        all_accepts.extend([a.lower().strip() for a in r.accept])

    expected = [
        "map",
        "footsteps",
        "echo",
        "keyboard",
        "coin",
        "wind",
        "stamp",
        "clock",
        "towel",
        "egg",
        "comb",
        "library",
        "window",
        "cold",
        "needle",
        "teapot",
        "short",
        "fire",
    ]

    for exp in expected:
        assert any(exp in acc for acc in all_accepts), f"Missing expected answer: {exp}"


def test_combo_lock_constraints():
    """Test that all combo locks have valid constraint types."""
    locks = load_combo_locks()
    valid_patterns = [
        "digit",
        "sum",
        "divisible",
        "palindrome",
        "even",
        "odd",
        "unique",
        "increasing",
        "decreasing",
        "greater",
        "less",
    ]

    for lock in locks:
        for constraint in lock.constraints:
            constraint_lower = constraint.lower()
            assert any(pattern in constraint_lower for pattern in valid_patterns), (
                f"Unrecognized constraint pattern: {constraint}"
            )
