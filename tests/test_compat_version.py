from typing import Optional

import pytest

from metta.common.compat_version import parse_compat_version


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.4.2", "0.4"),
        ("1.0.3", "1.0"),
        ("0.2.0.98", "0.2"),
        ("0.4.2.post1.dev375", "0.4"),
        ("not-a-version", None),
    ],
)
def test_parse_compat_version(version: str, expected: Optional[str]) -> None:
    assert parse_compat_version(version) == expected
