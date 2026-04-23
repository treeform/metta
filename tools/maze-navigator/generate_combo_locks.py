#!/usr/bin/env python3
"""Generate combo lock puzzles that require brute-force to solve.

Each puzzle has 4-6 constraints. No constraint alone should make the answer
obvious. Together they must yield exactly one solution.
"""

import json
import random
from collections import Counter
from pathlib import Path

# Precompute all 6-digit codes as digit tuples
ALL_CODES = []
ALL_DIGITS = []
for _n in range(100000, 1000000):
    ALL_CODES.append(_n)
    ALL_DIGITS.append(
        (
            ((_n // 100000) % 10),
            ((_n // 10000) % 10),
            ((_n // 1000) % 10),
            ((_n // 100) % 10),
            ((_n // 10) % 10),
            _n % 10,
        )
    )

ALL_CODES_SET = set(range(100000, 1000000))


def make_filter(predicate):
    """Return the set of codes satisfying predicate(digits_tuple)."""
    return {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if predicate(d)}


# Pre-build reusable filter sets for common constraints
print("Precomputing filter sets...")

FILTER_DIGIT_SUM = {}
for s in range(0, 55):
    FILTER_DIGIT_SUM[s] = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if sum(d) == s}

FILTER_DIVISIBLE = {}
for p in [7, 11, 13, 17, 19, 23, 29, 31, 37]:
    FILTER_DIVISIBLE[p] = {c for c in ALL_CODES if c % p == 0}

FILTER_NO_ZEROS = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if 0 not in d}

FILTER_ALT_PARITY = {
    ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if all((d[j] % 2) != (d[j + 1] % 2) for j in range(5))
}

FILTER_MAX_COUNT_2 = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if max(Counter(d).values()) <= 2}

FILTER_FIRST_GT_LAST = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[0] > d[5]}
FILTER_FIRST_LT_LAST = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[0] < d[5]}

FILTER_FIRST_EVEN = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[0] % 2 == 0}
FILTER_FIRST_ODD = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[0] % 2 == 1}
FILTER_LAST_EVEN = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[5] % 2 == 0}
FILTER_LAST_ODD = {ALL_CODES[i] for i, d in enumerate(ALL_DIGITS) if d[5] % 2 == 1}

print("Done precomputing.")


def constraint_generators(digits, code_num, rng):
    """Return list of (description, filter_set) for a given code."""
    d = digits
    results = []

    # Digit sum
    s = sum(d)
    results.append((f"The digits sum to {s}", FILTER_DIGIT_SUM[s]))

    # Divisibility
    for p in [7, 11, 13, 17, 19, 23, 29, 31, 37]:
        if code_num % p == 0:
            results.append((f"The code is divisible by {p}", FILTER_DIVISIBLE[p]))

    # Product of digits (skip if zero or huge)
    product = 1
    for x in d:
        product *= x
    if 0 < product <= 100000:
        filt = {ALL_CODES[i] for i, dd in enumerate(ALL_DIGITS) if _prod(dd) == product}
        results.append((f"The product of all digits is {product}", filt))

    # Parity constraints
    if d[0] % 2 == 0:
        results.append(("The first digit is even", FILTER_FIRST_EVEN))
    else:
        results.append(("The first digit is odd", FILTER_FIRST_ODD))

    if d[5] % 2 == 0:
        results.append(("The last digit is even", FILTER_LAST_EVEN))
    else:
        results.append(("The last digit is odd", FILTER_LAST_ODD))

    # First + last sum
    s_fl = d[0] + d[5]
    filt = {ALL_CODES[i] for i, dd in enumerate(ALL_DIGITS) if dd[0] + dd[5] == s_fl}
    results.append((f"The first and last digits sum to {s_fl}", filt))

    # Third + fourth sum
    s_34 = d[2] + d[3]
    filt = {ALL_CODES[i] for i, dd in enumerate(ALL_DIGITS) if dd[2] + dd[3] == s_34}
    results.append((f"The third and fourth digits sum to {s_34}", filt))

    # No zeros
    if 0 not in d:
        results.append(("The code contains no zeros", FILTER_NO_ZEROS))

    # Alternating parity
    if all((d[j] % 2) != (d[j + 1] % 2) for j in range(5)):
        results.append(("The digits alternate between even and odd", FILTER_ALT_PARITY))

    # Max digit count <= 2
    if max(Counter(d).values()) <= 2:
        results.append(("No digit appears more than twice", FILTER_MAX_COUNT_2))

    # Greater/less than (round to 50k boundaries)
    threshold_gt = (code_num // 50000) * 50000
    if threshold_gt >= 100000:
        filt = {c for c in ALL_CODES if c > threshold_gt}
        results.append((f"The code is greater than {threshold_gt}", filt))

    threshold_lt = ((code_num // 50000) + 1) * 50000
    if threshold_lt <= 999999:
        filt = {c for c in ALL_CODES if c < threshold_lt}
        results.append((f"The code is less than {threshold_lt}", filt))

    # One specific middle digit (pick one randomly)
    pos_names = ["second", "third", "fourth", "fifth"]
    pos_idxs = [1, 2, 3, 4]
    i = rng.randint(0, 3)
    val = d[pos_idxs[i]]
    filt = {ALL_CODES[j] for j, dd in enumerate(ALL_DIGITS) if dd[pos_idxs[i]] == val}
    results.append((f"The {pos_names[i]} digit is {val}", filt))

    # First > last or first < last
    if d[0] > d[5]:
        results.append(("The first digit is greater than the last digit", FILTER_FIRST_GT_LAST))
    elif d[0] < d[5]:
        results.append(("The first digit is less than the last digit", FILTER_FIRST_LT_LAST))

    # Adjacent pair difference (pick one randomly)
    adj_i = rng.randint(0, 4)
    diff = abs(d[adj_i] - d[adj_i + 1])
    pos_pair_names = ["first and second", "second and third", "third and fourth", "fourth and fifth", "fifth and sixth"]
    filt = {ALL_CODES[j] for j, dd in enumerate(ALL_DIGITS) if abs(dd[adj_i] - dd[adj_i + 1]) == diff}
    results.append((f"The difference between the {pos_pair_names[adj_i]} digits is {diff}", filt))

    # Odd-position sum (1st + 3rd + 5th)
    s_odd = d[0] + d[2] + d[4]
    filt = {ALL_CODES[j] for j, dd in enumerate(ALL_DIGITS) if dd[0] + dd[2] + dd[4] == s_odd}
    results.append((f"The sum of the first, third, and fifth digits is {s_odd}", filt))

    # Even-position sum (2nd + 4th + 6th)
    s_even = d[1] + d[3] + d[5]
    filt = {ALL_CODES[j] for j, dd in enumerate(ALL_DIGITS) if dd[1] + dd[3] + dd[5] == s_even}
    results.append((f"The sum of the second, fourth, and sixth digits is {s_even}", filt))

    return results


def _prod(d):
    p = 1
    for x in d:
        p *= x
    return p


def generate_one(rng, max_attempts=500):
    """Generate a single combo lock puzzle."""
    for _ in range(max_attempts):
        code_num = rng.randint(100000, 999999)
        digits = tuple((code_num // (10 ** (5 - i))) % 10 for i in range(6))

        available = constraint_generators(digits, code_num, rng)
        rng.shuffle(available)

        chosen_descs = []
        remaining = ALL_CODES_SET.copy()

        for desc, filt in available:
            # Skip if description prefix overlaps with existing
            prefix = " ".join(desc.split()[:3])
            if any(prefix == " ".join(existing.split()[:3]) for existing in chosen_descs):
                continue

            new_remaining = remaining & filt
            if len(new_remaining) == 0:
                continue

            # Don't add a constraint that barely helps (less than 10% reduction)
            if len(new_remaining) > len(remaining) * 0.9:
                continue

            if len(new_remaining) == 1:
                if len(chosen_descs) >= 3:  # Need at least 4 total
                    chosen_descs.append(desc)
                    remaining = new_remaining
                    break
                continue  # Too few constraints, skip this one

            chosen_descs.append(desc)
            remaining = new_remaining

            if len(chosen_descs) >= 6:
                break

        if len(remaining) == 1 and remaining.pop() == code_num and 4 <= len(chosen_descs) <= 6:
            return {
                "constraints": chosen_descs,
                "answer": str(code_num),
            }

    return None


def main():
    rng = random.Random(42)
    puzzles = []
    attempts = 0

    print("Generating combo lock puzzles...")
    while len(puzzles) < 10:
        attempts += 1
        result = generate_one(rng)
        if result is not None:
            puzzles.append(result)
            n = len(result["constraints"])
            print(f"  [{len(puzzles)}/10] answer={result['answer']} ({n} constraints, attempt {attempts})")
            for c in result["constraints"]:
                print(f"         {c}")

    output_path = Path(__file__).parent / "data" / "combo_locks.json"
    with open(output_path, "w") as f:
        json.dump(puzzles, f, indent=2)
    print(f"\nWrote {len(puzzles)} puzzles to {output_path}")

    # Cross-validate with the existing validator
    print("\nCross-validating with validate_puzzles.py...")
    from validate_puzzles import validate_combo_locks  # noqa: PLC0415

    validate_combo_locks(output_path)


if __name__ == "__main__":
    main()
