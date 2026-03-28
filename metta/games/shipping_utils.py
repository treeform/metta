"""Shared helpers for game shipping audits and release gates."""

from __future__ import annotations

from typing import Sequence


def percentile(values: Sequence[float], q: float) -> float:
    """Return percentile from an already sorted sequence."""
    if not values:
        raise ValueError("values must not be empty")
    if q <= 0:
        return values[0]
    if q >= 1:
        return values[-1]
    idx = q * (len(values) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(values) - 1)
    frac = idx - lo
    return values[lo] * (1.0 - frac) + values[hi] * frac
