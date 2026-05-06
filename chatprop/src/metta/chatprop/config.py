from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

ExpandedPath = Annotated[Path, BeforeValidator(lambda value: Path(value).expanduser())]


def default_state_dir() -> Path:
    return Path.home() / ".chatprop"


def default_config_path() -> Path:
    return default_state_dir() / "config.toml"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class SourceConfig(_FrozenModel):
    path: ExpandedPath


class DaemonConfig(_FrozenModel):
    poll_interval_seconds: int = Field(default=30, ge=1)
    inactivity_threshold_seconds: int = Field(default=60, ge=0)


class ChatpropConfig(_FrozenModel):
    claude_code: SourceConfig = Field(default_factory=lambda: SourceConfig(path="~/.claude/projects"))
    codex: SourceConfig = Field(default_factory=lambda: SourceConfig(path="~/.codex/sessions"))
    daemon: DaemonConfig = Field(default_factory=DaemonConfig)
    state_dir: ExpandedPath = Field(default_factory=default_state_dir)


class _SourcesConfig(_FrozenModel):
    claude_code: SourceConfig = Field(
        default_factory=lambda: SourceConfig(path="~/.claude/projects"), alias="claude-code"
    )
    codex: SourceConfig = Field(default_factory=lambda: SourceConfig(path="~/.codex/sessions"))


class _StateConfig(_FrozenModel):
    dir: ExpandedPath = Field(default_factory=default_state_dir)


class _ConfigFile(_FrozenModel):
    sources: _SourcesConfig = Field(default_factory=_SourcesConfig)
    daemon: DaemonConfig = Field(default_factory=DaemonConfig)
    state: _StateConfig = Field(default_factory=_StateConfig)


def load_config(path: Path | None = None) -> ChatpropConfig:
    resolved_path = (path or default_config_path()).expanduser()
    raw = tomllib.load(resolved_path.open("rb")) if resolved_path.is_file() else {}
    parsed = _ConfigFile.model_validate(raw)
    return ChatpropConfig(
        claude_code=parsed.sources.claude_code,
        codex=parsed.sources.codex,
        daemon=parsed.daemon,
        state_dir=parsed.state.dir,
    )
