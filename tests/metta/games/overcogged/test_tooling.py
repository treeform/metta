from __future__ import annotations

import json

import pytest

from metta.games.overcogged.tooling import parse_csv, parse_int_csv, write_json_output


def test_parse_csv_trims_and_drops_empty_values() -> None:
    assert parse_csv(" hard, ,tight_hub , ") == ["hard", "tight_hub"]


def test_parse_int_csv_requires_at_least_one_value() -> None:
    with pytest.raises(ValueError, match="agent_counts"):
        parse_int_csv(" , ", field_name="agent_counts")


def test_write_json_output_creates_parent_directory(tmp_path) -> None:
    output_path = tmp_path / "nested" / "audit.json"
    write_json_output(str(output_path), {"passed": True})
    assert json.loads(output_path.read_text(encoding="utf-8")) == {"passed": True}
