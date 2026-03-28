from recipes.game.common import (
    build_production_gate_report,
    parse_variants,
    production_gate_check,
    resolve_num_agents,
)


def test_parse_variants_handles_csv_string() -> None:
    assert parse_variants("hard, compact , rush") == ["hard", "compact", "rush"]


def test_parse_variants_handles_sequence() -> None:
    assert parse_variants(["hard", "compact"]) == ["hard", "compact"]


def test_parse_variants_handles_none() -> None:
    assert parse_variants(None) == []


def test_resolve_num_agents_prefers_cogs() -> None:
    assert resolve_num_agents(num_agents=8, cogs=12) == 12


def test_resolve_num_agents_falls_back_to_default() -> None:
    assert resolve_num_agents(num_agents=None, cogs=None, default=40) == 40


def test_build_production_gate_report_tracks_failed_checks() -> None:
    report = build_production_gate_report(
        "demo",
        [
            production_gate_check("soak", passed=True),
            production_gate_check("determinism", passed=False, detail="mismatch"),
        ],
        metrics={"episodes": 12},
    )

    assert report.production_ready is False
    assert report.failed_checks == ["determinism"]
    assert report.metrics["episodes"] == 12
