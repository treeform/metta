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
    monkeypatch.setattr(amongthem, "_wait_for_port", lambda _host, _port: None)
    monkeypatch.setattr(amongthem, "_port_accepts_connections", lambda _host, _port, _process=None: True)
    monkeypatch.setattr(amongthem, "_compile_nim_target", fake_compile)
    monkeypatch.setattr(amongthem, "_start_process", fake_start)
    return compiled, launches


def _server_config_from_launch(launch: tuple[Path, Path, list[str]]) -> dict[str, int]:
    for arg in launch[2]:
        if arg.startswith("--config:"):
            return json.loads(arg.removeprefix("--config:"))
    raise AssertionError("server launch did not include --config")


def test_amongthem_train_delegates_to_native_bitworld_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_train(**kwargs: object) -> object:
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(amongthem.bitworld_external, "train", fake_train)

    tool = amongthem.train(bitworld_repo_path="/tmp/bitworld", num_envs=2, total_timesteps=128, episode_steps=2)

    assert tool is sentinel
    assert captured["bitworld_repo_path"] == "/tmp/bitworld"
    assert captured["num_envs"] == 2
    assert captured["total_timesteps"] == 128
    assert captured["episode_steps"] == 2
    assert captured["observation_mode"] == "state"
    assert captured["imposter_count"] == 0
    assert captured["button_calls"] == 0
    assert captured["state_grid"] is False


def test_amongthem_play_launches_server_ai_and_native_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    compiled, launches = _capture_launches(monkeypatch)

    tool = amongthem.play()
    tool.repo_path = str(tmp_path)
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    assert compiled == ["among_them/among_them.nim", "among_them/players/nottoodumb.nim", "client/client.nim"]
    assert len(launches) == 6
    assert launches[0][0] == tmp_path / "among_them" / "among_them"
    assert launches[0][1] == tmp_path / "among_them"
    assert _server_config_from_launch(launches[0]) == {"seed": 0, "minPlayers": 5}
    assert launches[1][2][-1] == "--name:ai1"
    assert launches[4][2][-1] == "--name:ai4"
    assert launches[5][0] == tmp_path / "client" / "client"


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
    assert launches[5][0] == tmp_path / "client" / "client.exe"

    launches.clear()
    watch_tool = amongthem.watch()
    watch_tool.repo_path = str(tmp_path)
    watch_tool.compile_sources = False
    watch_tool.open_browser = False
    watch_tool.duration = 0.0

    assert watch_tool.invoke({}) == 0
    assert launches[0][0] == tmp_path / "among_them" / "among_them.exe"
    assert launches[1][0] == tmp_path / "among_them" / "players" / "nottoodumb.exe"


def test_amongthem_watch_launches_five_ai_clients_and_global_observer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    compiled, launches = _capture_launches(monkeypatch)
    opened_urls: list[str] = []
    monkeypatch.setattr(amongthem.webbrowser, "open", lambda url: opened_urls.append(url))

    tool = amongthem.watch()
    tool.repo_path = str(tmp_path)
    tool.duration = 0.0

    assert tool.invoke({}) == 0
    assert compiled == ["among_them/among_them.nim", "among_them/players/nottoodumb.nim"]
    assert len(launches) == 6
    assert _server_config_from_launch(launches[0]) == {"seed": 0, "minPlayers": 5}
    assert launches[5][2][-1] == "--name:ai5"
    assert opened_urls == [f"{(tmp_path / 'global_client' / 'index.html').as_uri()}?address=ws://localhost:4567/global"]
