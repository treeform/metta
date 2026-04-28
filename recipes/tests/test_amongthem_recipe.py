from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from recipes.game import amongthem


class _FakeProcess:
    returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9

    def wait(self) -> int:
        return int(self.returncode or 0)


class _FakeClientServer:
    def __init__(self) -> None:
        self.stopped = False

    def global_client_url(self, browser_host: str, game_port: int) -> str:
        return f"http://127.0.0.1:9000/global_client.html?address=ws://{browser_host}:{game_port}/global"

    def stop(self) -> None:
        self.stopped = True


def _capture_launches(monkeypatch: pytest.MonkeyPatch):
    compiled: list[str] = []
    launches: list[tuple[Path, Path, list[str]]] = []

    def fake_compile(root: Path, source_relative: str) -> Path:
        compiled.append(source_relative)
        return amongthem._binary_path(root, source_relative)

    def fake_start(
        processes: list[subprocess.Popen],
        executable: Path,
        cwd: Path,
        args: list[str],
    ) -> None:
        launches.append((executable, cwd, args))
        processes.append(_FakeProcess())  # type: ignore[arg-type]

    monkeypatch.setattr(amongthem, "_choose_port", lambda: 4567)
    monkeypatch.setattr(amongthem, "_port_accepts_connections", lambda _host, _port, _process=None: True)
    monkeypatch.setattr(amongthem, "_compile_nim_target", fake_compile)
    monkeypatch.setattr(amongthem, "_start_process", fake_start)
    return compiled, launches


def _server_config_from_launch(launch: tuple[Path, Path, list[str]]) -> dict[str, int]:
    for arg in launch[2]:
        if arg.startswith("--config:"):
            return json.loads(arg.removeprefix("--config:"))
    raise AssertionError("server launch did not include --config")


def _write_game_config(repo_path: Path, min_players: int = 5) -> None:
    config_path = repo_path / "among_them" / "config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps({"gameId": "among_them", "minPlayers": min_players}), encoding="utf-8")


def _write_fake_bitworld_pufferlib(repo_path: Path) -> None:
    module_path = repo_path / "pufferlib" / "bitworld_pufferlib.py"
    module_path.parent.mkdir(parents=True, exist_ok=True)
    module_path.write_text(
        """
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCREEN_WIDTH = 2
SCREEN_HEIGHT = 2
STATE_FEATURES = 3
ACTION_MASKS = np.arange(27, dtype=np.uint8)
DEFAULT_ACTION_REPEAT = 1
AMONG_THEM_MAX_PLAYERS = 16


@dataclass(frozen=True)
class EnvironmentSpec:
    name: str
    metric_name: str = "task_progress"
    server_players: int = 5
    default_episode_steps: int = 512


def with_server_players(name: str, players: int) -> EnvironmentSpec:
    return EnvironmentSpec(name=name, server_players=players)
""",
        encoding="utf-8",
    )


def test_amongthem_train_delegates_to_native_bitworld_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_train(**kwargs: object) -> object:
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(amongthem.bitworld_external, "train", fake_train)

    tool = amongthem.train(
        bitworld_repo_path="/tmp/bitworld",
        config_path="among_them/test.json",
        num_envs=2,
        total_timesteps=128,
    )

    assert tool is sentinel
    assert captured["bitworld_repo_path"] == "/tmp/bitworld"
    assert captured["config_path"] == "among_them/test.json"
    assert captured["num_envs"] == 2
    assert captured["total_timesteps"] == 128


def test_amongthem_train_uses_game_config_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_train(**kwargs: object) -> object:
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(amongthem.bitworld_external, "train", fake_train)

    tool = amongthem.train(
        bitworld_repo_path="/tmp/bitworld",
        config_path="among_them/p16.json",
    )

    assert tool is sentinel
    assert captured["config_path"] == "among_them/p16.json"
    assert "players" not in captured
    assert "hidden_size" not in captured


def test_amongthem_train_builds_native_training_defaults_from_game_config(tmp_path: Path) -> None:
    _write_game_config(tmp_path)
    _write_fake_bitworld_pufferlib(tmp_path)

    tool = amongthem.train(
        bitworld_repo_path=str(tmp_path),
        num_envs=1,
        total_timesteps=128,
    )

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["repo_path"] == str(tmp_path)
    assert tool.training_env.external.kwargs["config_path"] == amongthem.DEFAULT_BITWORLD_CONFIG_PATH
    assert tool.training_env.external.kwargs["max_episode_steps"] == amongthem.bitworld_external.DEFAULT_EPISODE_STEPS
    assert tool.training_env.external.kwargs["frame_stack"] == amongthem.bitworld_external.DEFAULT_FRAME_STACK
    assert tool.training_env.external.kwargs["action_repeat"] == amongthem.bitworld_external.DEFAULT_ACTION_REPEAT
    assert tool.training_env.external.kwargs["observation_mode"] == amongthem.bitworld_external.DEFAULT_OBSERVATION_MODE
    assert "server_players" not in tool.training_env.external.kwargs
    assert tool.trainer.total_timesteps == 128
    assert tool.trainer.batch_size == 640


def test_amongthem_pufferlib_train_delegates_to_pufferlib_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_pufferlib_train(**kwargs: object) -> object:
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(amongthem.bitworld_external, "pufferlib_train", fake_pufferlib_train)

    tool = amongthem.pufferlib_train(
        bitworld_repo_path="/tmp/bitworld",
        config_path="among_them/p16.json",
    )

    assert tool is sentinel
    assert captured["bitworld_repo_path"] == "/tmp/bitworld"
    assert captured["config_path"] == "among_them/p16.json"
    assert "players" not in captured
    assert "hidden_size" not in captured
    assert "horizon" not in captured


def test_amongthem_play_launches_server_ai_and_native_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    compiled, launches = _capture_launches(monkeypatch)
    _write_game_config(tmp_path)

    tool = amongthem.play()
    tool.repo_path = str(tmp_path)
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    assert compiled == [
        "among_them/among_them.nim",
        "among_them/players/nottoodumb.nim",
        "clients/player_client.nim",
    ]
    assert len(launches) == 6
    assert launches[0][0] == tmp_path / "among_them" / "among_them"
    assert launches[0][1] == tmp_path / "among_them"
    assert _server_config_from_launch(launches[0]) == {"seed": 0, "minPlayers": 5}
    assert launches[1][2][-1] == "--name:ai1"
    assert launches[4][2][-1] == "--name:ai4"
    assert launches[5][0] == tmp_path / "clients" / "player_client"


def test_amongthem_play_retries_auto_port_when_server_exits_before_listening(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _compiled, launches = _capture_launches(monkeypatch)
    ports = iter([4567, 4568])
    accepts = iter([False, True])
    monkeypatch.setattr(amongthem, "_choose_port", lambda: next(ports))
    monkeypatch.setattr(amongthem, "_port_accepts_connections", lambda _host, _port, _process=None: next(accepts))

    tool = amongthem.play()
    tool.repo_path = str(tmp_path)
    tool.launch_client = False
    tool.ai_clients = 0
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    server_ports = [launch[2][1] for launch in launches]
    assert server_ports == ["--port:4567", "--port:4568"]


def test_amongthem_precompiled_binaries_use_platform_suffix(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _compiled, launches = _capture_launches(monkeypatch)
    _write_game_config(tmp_path)

    def fake_binary_path(root: Path, source_relative: str) -> Path:
        return root / Path(source_relative).with_suffix(".exe")

    monkeypatch.setattr(amongthem, "_binary_path", fake_binary_path)

    play_tool = amongthem.play()
    play_tool.repo_path = str(tmp_path)
    play_tool.compile_sources = False
    play_tool.duration = 0.0

    assert play_tool.invoke({}) == 0
    assert launches[0][0] == tmp_path / "among_them" / "among_them.exe"
    assert launches[1][0] == tmp_path / "among_them" / "players" / "nottoodumb.exe"
    assert launches[5][0] == tmp_path / "clients" / "player_client.exe"

    launches.clear()
    watch_tool = amongthem.watch()
    watch_tool.repo_path = str(tmp_path)
    watch_tool.compile_sources = False
    watch_tool.open_browser = False
    watch_tool.duration = 0.0
    monkeypatch.setattr(amongthem, "start_client_server", lambda _root: _FakeClientServer())

    assert watch_tool.invoke({}) == 0
    assert launches[0][0] == tmp_path / "among_them" / "among_them.exe"
    assert launches[1][0] == tmp_path / "among_them" / "players" / "nottoodumb.exe"


def test_amongthem_watch_launches_five_ai_clients_and_global_observer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    compiled, launches = _capture_launches(monkeypatch)
    _write_game_config(tmp_path)
    opened_urls: list[str] = []
    client_server = _FakeClientServer()
    monkeypatch.setattr(amongthem.webbrowser, "open", lambda url: opened_urls.append(url))
    monkeypatch.setattr(amongthem, "start_client_server", lambda _root: client_server)

    tool = amongthem.watch()
    tool.repo_path = str(tmp_path)
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    assert compiled == ["among_them/among_them.nim", "among_them/players/nottoodumb.nim"]
    assert len(launches) == 6
    assert _server_config_from_launch(launches[0]) == {"seed": 0, "minPlayers": 5}
    assert launches[5][2][-1] == "--name:ai5"
    assert opened_urls == ["http://127.0.0.1:9000/global_client.html?address=ws://localhost:4567/global"]
    assert client_server.stopped


def test_amongthem_replay_launches_replay_server_and_global_observer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    compiled, launches = _capture_launches(monkeypatch)
    opened_urls: list[str] = []
    client_server = _FakeClientServer()
    monkeypatch.setattr(amongthem.webbrowser, "open", lambda url: opened_urls.append(url))
    monkeypatch.setattr(amongthem, "start_client_server", lambda _root: client_server)
    replay_path = tmp_path / "match.bitreplay"

    tool = amongthem.replay(replay_path=str(replay_path))
    tool.repo_path = str(tmp_path)
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    assert compiled == ["among_them/among_them.nim"]
    assert len(launches) == 1
    assert launches[0][0] == tmp_path / "among_them" / "among_them"
    assert launches[0][1] == tmp_path / "among_them"
    assert f"--load-replay:{replay_path}" in launches[0][2]
    assert f"--save-replay:{replay_path}" not in launches[0][2]
    assert opened_urls == ["http://127.0.0.1:9000/global_client.html?address=ws://localhost:4567/global"]
    assert client_server.stopped
