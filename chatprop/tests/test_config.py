import tomllib
from pathlib import Path

import pytest

from metta.chatprop.config import default_state_dir, load_config


def test_load_config_uses_defaults_when_file_is_missing(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")

    assert config.claude_code.path == Path("~/.claude/projects").expanduser()
    assert config.codex.path == Path("~/.codex/sessions").expanduser()
    assert config.daemon.poll_interval_seconds == 30
    assert config.daemon.inactivity_threshold_seconds == 60
    assert config.state_dir == default_state_dir()


def test_load_config_rejects_malformed_toml(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("sources = [", encoding="utf-8")

    with pytest.raises(tomllib.TOMLDecodeError):
        load_config(config_path)
