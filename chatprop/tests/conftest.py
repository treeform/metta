from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from metta.chatprop.config import ChatpropConfig, DaemonConfig, SourceConfig


@pytest.fixture
def make_chatprop_config() -> Callable[[Path], ChatpropConfig]:
    def _make_config(tmp_path: Path) -> ChatpropConfig:
        return ChatpropConfig(
            claude_code=SourceConfig(path=tmp_path / "claude"),
            codex=SourceConfig(path=tmp_path / "codex"),
            daemon=DaemonConfig(
                poll_interval_seconds=1,
                inactivity_threshold_seconds=0,
            ),
            state_dir=tmp_path / "state",
        )

    return _make_config
