import pytest

from metta.app_backend.tournament.season_resolver import parse_season_ref


@pytest.mark.parametrize(
    ("season_ref", "expected"),
    [
        ("beta-cogsguard", ("beta-cogsguard", None)),
        ("beta-cogsguard:v2", ("beta-cogsguard", 2)),
        ("beta-cogsguard:3", ("beta-cogsguard", 3)),
        ("foo:bar:v2", ("foo:bar", 2)),
        ("beta-cogsguard:invalid", ("beta-cogsguard:invalid", None)),
        ("beta-cogsguard:vX", ("beta-cogsguard:vX", None)),
        ("beta-cogsguard:v", ("beta-cogsguard:v", None)),
    ],
)
def test_parse_season_ref(season_ref: str, expected: tuple[str, int | None]) -> None:
    assert parse_season_ref(season_ref) == expected
