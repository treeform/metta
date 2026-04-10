"""Datadog synthetic test definitions as code.

To sync synthetics: uv run python -m devops.datadog.cli synthetics sync
To preview:         uv run python -m devops.datadog.cli synthetics sync --dry-run
"""

from __future__ import annotations

from devops.datadog.synthetics.synthetic_model import SyntheticTest, synthetic_key_tag_for_name
from devops.datadog.synthetics.tests import get_synthetic_tests


def get_all_synthetic_configs(env: str = "production") -> list[dict]:
    """Collect all synthetic test definitions and return as dicts for the API client."""
    return [test.to_dict(env=env) for test in get_synthetic_tests()]


__all__ = [
    "SyntheticTest",
    "get_all_synthetic_configs",
    "get_synthetic_tests",
    "synthetic_key_tag_for_name",
]
