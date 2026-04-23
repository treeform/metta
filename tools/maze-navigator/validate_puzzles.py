#!/usr/bin/env python3
"""Validator for combo lock puzzles.

Brute-forces all 6-digit numbers (100000-999999) for each constraint set
and verifies exactly one solution exists that matches the answer field.
"""

import json
import re
from collections import Counter
from pathlib import Path


def parse_constraint(constraint: str, code: str) -> bool:
    """Check if a 6-digit code satisfies a given constraint.

    Args:
        constraint: Natural language constraint string
        code: 6-digit string to check

    Returns:
        True if code satisfies constraint, False otherwise
    """
    digits = [int(d) for d in code]

    # Sum of specific positions (must be checked before general digit sum)
    pos_sum_pat = r"sum of the (first, third, and fifth|second, fourth, and sixth) digits is (\d+)"
    if match := re.search(pos_sum_pat, constraint, re.IGNORECASE):
        which = match.group(1).lower()
        target = int(match.group(2))
        if "first" in which:
            return digits[0] + digits[2] + digits[4] == target
        else:
            return digits[1] + digits[3] + digits[5] == target

    # Pair sum (e.g. "The third and fourth digits sum to 14") - must be before general digit sum
    if match := re.search(r"(\w+) and (\w+) digits sum to (\d+)", constraint, re.IGNORECASE):
        word_to_idx = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "last": 5}
        idx1 = word_to_idx.get(match.group(1).lower())
        idx2 = word_to_idx.get(match.group(2).lower())
        target = int(match.group(3))
        if idx1 is not None and idx2 is not None:
            return digits[idx1] + digits[idx2] == target

    # Difference between pair
    if match := re.search(r"difference between the (\w+) and (\w+) digits is (\d+)", constraint, re.IGNORECASE):
        word_to_idx = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "last": 5}
        idx1 = word_to_idx.get(match.group(1).lower())
        idx2 = word_to_idx.get(match.group(2).lower())
        target = int(match.group(3))
        if idx1 is not None and idx2 is not None:
            return abs(digits[idx1] - digits[idx2]) == target

    # First digit less/greater than last digit
    if re.search(r"first digit is greater than the last digit", constraint, re.IGNORECASE):
        return digits[0] > digits[5]

    if re.search(r"first digit is less than the last digit", constraint, re.IGNORECASE):
        return digits[0] < digits[5]

    # General sum constraints - "The digits sum to N"
    if match := re.search(r"^The digits?(?: that)? sum to (\d+)$", constraint, re.IGNORECASE):
        target = int(match.group(1))
        return sum(digits) == target

    # Divisibility constraints
    if match := re.search(r"divisible by (\d+)", constraint, re.IGNORECASE):
        divisor = int(match.group(1))
        return int(code) % divisor == 0

    # Digit repetition constraints
    if match := re.search(r"no digit appears more than (\w+)(?: times?)?", constraint, re.IGNORECASE):
        word_to_num = {"once": 1, "twice": 2, "three": 3, "four": 4, "one": 1, "two": 2}
        max_count = word_to_num.get(match.group(1).lower(), int(match.group(1)) if match.group(1).isdigit() else None)
        if max_count is None:
            raise ValueError(f"Could not parse count from: {match.group(1)}")
        counts = Counter(digits)
        return all(count <= max_count for count in counts.values())

    # No zeros
    if re.search(r"contains? no zeros?", constraint, re.IGNORECASE):
        return "0" not in code

    # Strictly increasing/decreasing
    inc_dec_pat = r"(first|last|all) (\w+) digits? (?:are|is) strictly (increasing|decreasing)"
    if match := re.search(inc_dec_pat, constraint, re.IGNORECASE):
        position = match.group(1).lower()
        count_word = match.group(2).lower()
        direction = match.group(3).lower()

        word_to_num = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        count = word_to_num.get(count_word, int(count_word) if count_word.isdigit() else 6)

        if position == "first":
            subset = digits[:count]
        elif position == "last":
            subset = digits[-count:]
        else:  # all
            subset = digits

        if direction == "increasing":
            return all(subset[i] < subset[i + 1] for i in range(len(subset) - 1))
        else:  # decreasing
            return all(subset[i] > subset[i + 1] for i in range(len(subset) - 1))

    # Palindrome
    if re.search(r"palindrome", constraint, re.IGNORECASE):
        return code == code[::-1]

    # All even/odd
    if re.search(r"all (?:digits? (?:are|is) )?even", constraint, re.IGNORECASE):
        return all(d % 2 == 0 for d in digits)

    if re.search(r"all (?:digits? (?:are|is) )?odd", constraint, re.IGNORECASE):
        return all(d % 2 == 1 for d in digits)

    # Specific digit at position
    if match := re.search(r"(\w+) digit is (\d)", constraint, re.IGNORECASE):
        position_word = match.group(1).lower()
        digit_value = int(match.group(2))

        word_to_idx = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "last": 5}
        idx = word_to_idx.get(position_word)
        if idx is not None:
            return digits[idx] == digit_value

    # First digit less/greater than N
    if match := re.search(r"first digit is less than (\d)", constraint, re.IGNORECASE):
        threshold = int(match.group(1))
        return digits[0] < threshold

    if match := re.search(r"first digit is greater than (\d)", constraint, re.IGNORECASE):
        threshold = int(match.group(1))
        return digits[0] > threshold

    # Adjacent digits sum to X
    if match := re.search(r"adjacent digits sum to (\d+)", constraint, re.IGNORECASE):
        target = int(match.group(1))
        return all(digits[i] + digits[i + 1] == target for i in range(5))

    # Contains specific digit
    if match := re.search(r"contains (?:the digit )?(\d)", constraint, re.IGNORECASE):
        digit_value = int(match.group(1))
        return digit_value in digits

    # Does not contain specific digit
    if match := re.search(r"does not contain (?:the digit )?(\d)", constraint, re.IGNORECASE):
        digit_value = int(match.group(1))
        return digit_value not in digits

    # Unique digits
    if re.search(r"all digits (?:are )?unique", constraint, re.IGNORECASE):
        return len(set(digits)) == 6

    # Consecutive digits
    if re.search(r"contains? (?:at least )?(\w+) consecutive digits?", constraint, re.IGNORECASE):
        # This is complex, skip for now
        pass

    # Product of digits
    if match := re.search(r"product of (?:all )?digits? is (\d+)", constraint, re.IGNORECASE):
        target = int(match.group(1))
        product = 1
        for d in digits:
            product *= d
        return product == target

    # Even/odd at specific positions
    if match := re.search(r"(\w+) digit is (even|odd)", constraint, re.IGNORECASE):
        position_word = match.group(1).lower()
        parity = match.group(2).lower()

        word_to_idx = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "last": 5}
        idx = word_to_idx.get(position_word)
        if idx is not None:
            if parity == "even":
                return digits[idx] % 2 == 0
            else:
                return digits[idx] % 2 == 1

    # Ascending or descending (not strictly)
    if re.search(r"digits? (?:are )?in ascending order", constraint, re.IGNORECASE):
        return all(digits[i] <= digits[i + 1] for i in range(5))

    if re.search(r"digits? (?:are )?in descending order", constraint, re.IGNORECASE):
        return all(digits[i] >= digits[i + 1] for i in range(5))

    # No repeated digits
    if re.search(r"no repeated digits?", constraint, re.IGNORECASE):
        return len(set(digits)) == 6

    # Alternating even/odd
    if re.search(r"alternating even and odd", constraint, re.IGNORECASE):
        for i in range(5):
            if (digits[i] % 2) == (digits[i + 1] % 2):
                return False
        return True

    # Greater than / less than
    if match := re.search(r"greater than (\d+)", constraint, re.IGNORECASE):
        threshold = int(match.group(1))
        return int(code) > threshold

    if match := re.search(r"less than (\d+)", constraint, re.IGNORECASE):
        threshold = int(match.group(1))
        return int(code) < threshold

    # Default: couldn't parse constraint
    raise ValueError(f"Could not parse constraint: {constraint}")


def find_solutions(constraints: list[str]) -> list[str]:
    """Find all 6-digit codes that satisfy all constraints.

    Args:
        constraints: List of constraint strings

    Returns:
        List of 6-digit code strings that satisfy all constraints
    """
    solutions = []

    for code_num in range(100000, 1000000):
        code = str(code_num)

        try:
            if all(parse_constraint(c, code) for c in constraints):
                solutions.append(code)
        except ValueError as e:
            print(f"Error parsing constraint: {e}")
            return []

    return solutions


def validate_combo_locks(filepath: str | Path) -> bool:
    """Validate all combo lock puzzles have exactly one solution.

    Args:
        filepath: Path to combo_locks.json file

    Returns:
        True if all puzzles are valid, False otherwise
    """
    with open(filepath) as f:
        locks = json.load(f)

    all_valid = True

    for i, lock in enumerate(locks, 1):
        constraints = lock["constraints"]
        expected_answer = lock["answer"]

        print(f"\nValidating lock {i}/{len(locks)}...")
        print(f"Constraints: {constraints}")
        print(f"Expected answer: {expected_answer}")

        solutions = find_solutions(constraints)

        if len(solutions) == 0:
            print("  ❌ FAIL: No solutions found!")
            all_valid = False
        elif len(solutions) == 1:
            if solutions[0] == expected_answer:
                print("  ✓ PASS: Unique solution matches expected answer")
            else:
                print(f"  ❌ FAIL: Unique solution {solutions[0]} does not match expected {expected_answer}")
                all_valid = False
        else:
            print(f"  ❌ FAIL: Multiple solutions found ({len(solutions)})")
            print(f"     Solutions: {solutions[:10]}{'...' if len(solutions) > 10 else ''}")
            all_valid = False

    return all_valid


if __name__ == "__main__":
    data_dir = Path(__file__).parent / "data"
    combo_locks_file = data_dir / "combo_locks.json"

    if not combo_locks_file.exists():
        print(f"Error: {combo_locks_file} not found")
        exit(1)

    print("=" * 60)
    print("COMBO LOCK VALIDATOR")
    print("=" * 60)

    is_valid = validate_combo_locks(combo_locks_file)

    print("\n" + "=" * 60)
    if is_valid:
        print("✓ ALL COMBO LOCKS VALID")
    else:
        print("❌ SOME COMBO LOCKS INVALID")
    print("=" * 60)

    exit(0 if is_valid else 1)
