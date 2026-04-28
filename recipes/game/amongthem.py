"""Canonical Among Them recipe bridge for BitWorld."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import webbrowser
from functools import lru_cache
from pathlib import Path

from pydantic import Field

from cogames.cli.base import console
from cogames.cli.bitworld import start_client_server
from metta.agent.policy import PolicyArchitecture
from metta.common.tool import Tool
from metta.rl.external_envs.bitworld import (
    DEFAULT_BITWORLD_CONFIG_PATH,
    DEFAULT_BITWORLD_REPO_PATH,
    bitworld_server_players,
    resolve_bitworld_repo_path,
)
from metta.rl.training.teacher import TeacherConfig
from metta.tools.train import TrainTool
from recipes.external import bitworld as bitworld_external

DEFAULT_AI_CLIENT = "nottoodumb"
DEFAULT_HOST = "localhost"
BITWORLD_CLIENT_SOURCE = "clients/player_client.nim"
PROCESS_POLL_SECONDS = 0.1
STARTUP_TIMEOUT_SECONDS = 8.0
SERVER_START_ATTEMPTS = 5
STOP_TIMEOUT_SECONDS = 2.0
OPTIONAL_EXTRA = "bitworld"


def _binary_path(root: Path, source_relative: str) -> Path:
    suffix = ".exe" if os.name == "nt" else ""
    return root / Path(source_relative).with_suffix(suffix)


def _choose_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
        server_socket.bind(("127.0.0.1", 0))
        return int(server_socket.getsockname()[1])


def _port_accepts_connections(host: str, port: int, process: subprocess.Popen | None = None) -> bool:
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            return False
        for family, socket_type, proto, _canonname, sockaddr in addresses:
            with socket.socket(family, socket_type, proto) as probe:
                probe.settimeout(PROCESS_POLL_SECONDS)
                if probe.connect_ex(sockaddr) == 0:
                    return True
        time.sleep(PROCESS_POLL_SECONDS)
    return False


@lru_cache(maxsize=None)
def _sync_nim_dependencies(root: Path) -> None:
    lockfile = root / "nimby.lock"
    if lockfile.exists():
        subprocess.run(["nimby", "-g", "sync", lockfile.name], cwd=root, check=True)


def _compile_nim_target(root: Path, source_relative: str) -> Path:
    _sync_nim_dependencies(root)
    subprocess.run(["nim", "c", source_relative], cwd=root, check=True)
    return _binary_path(root, source_relative)


def _normalize_player_source(player_name: str) -> str:
    source = Path(player_name)
    if source.suffix != ".nim":
        source = source.with_suffix(".nim")
    if len(source.parts) == 1:
        source = Path("among_them") / "players" / source
    return source.as_posix()


def _start_process(processes: list[subprocess.Popen], executable: Path, cwd: Path, args: list[str]) -> None:
    processes.append(subprocess.Popen([str(executable), *args], cwd=cwd))


def _start_server(
    processes: list[subprocess.Popen],
    server_binary: Path,
    cwd: Path,
    *,
    host: str,
    requested_port: int,
    seed: int,
    min_players: int,
    save_replay_path: str | None,
    load_replay_path: str | None = None,
) -> int:
    attempts = 1 if requested_port else SERVER_START_ATTEMPTS
    for _attempt in range(attempts):
        port = requested_port or _choose_port()
        args = [f"--address:{host}", f"--port:{port}", f"--config:{_server_config(seed, min_players)}"]
        if save_replay_path is not None:
            args.append(f"--save-replay:{save_replay_path}")
        if load_replay_path is not None:
            args.append(f"--load-replay:{load_replay_path}")
        _start_process(processes, server_binary, cwd, args)
        process = processes[-1]
        if _port_accepts_connections(host, port, process):
            return port
        _stop_processes([process])
        processes.remove(process)
    raise RuntimeError(f"BitWorld server did not accept connections after {attempts} startup attempts")


def _stop_processes(processes: list[subprocess.Popen]) -> None:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()

    deadline = time.monotonic() + STOP_TIMEOUT_SECONDS
    while any(process.poll() is None for process in processes) and time.monotonic() < deadline:
        time.sleep(PROCESS_POLL_SECONDS)

    for process in reversed(processes):
        if process.poll() is None:
            process.kill()
        process.wait()


def _wait_for_processes(processes: list[subprocess.Popen], duration: float | None) -> int:
    deadline = None if duration is None else time.monotonic() + duration
    while True:
        for process in processes:
            return_code = process.poll()
            if return_code is not None:
                return int(return_code)
        if deadline is not None and time.monotonic() >= deadline:
            return 0
        time.sleep(PROCESS_POLL_SECONDS)


def _server_config(seed: int, min_players: int) -> str:
    return json.dumps({"seed": seed, "minPlayers": min_players}, separators=(",", ":"))


class AmongThemPlayTool(Tool):
    repo_path: str | None = Field(
        default=DEFAULT_BITWORLD_REPO_PATH,
        description="BitWorld checkout path, or package://bitworld to use the installed optional dependency.",
    )
    host: str = DEFAULT_HOST
    port: int = 0
    seed: int = 0
    ai_clients: int | None = None
    ai_client: str = DEFAULT_AI_CLIENT
    ai_gui: bool = False
    launch_client: bool = True
    screen_only: bool = False
    compile_sources: bool = True
    duration: float | None = None
    save_replay_path: str | None = None

    def invoke(self, args: dict[str, str]) -> int:
        del args
        root = resolve_bitworld_repo_path(self.repo_path)
        player_source = _normalize_player_source(self.ai_client)
        server_binary = _binary_path(root, "among_them/among_them")
        player_binary = _binary_path(root, player_source)
        client_binary = _binary_path(root, BITWORLD_CLIENT_SOURCE)

        if self.compile_sources:
            server_binary = _compile_nim_target(root, "among_them/among_them.nim")
            player_binary = _compile_nim_target(root, player_source)
            if self.launch_client:
                client_binary = _compile_nim_target(root, BITWORLD_CLIENT_SOURCE)

        processes: list[subprocess.Popen] = []
        try:
            ai_clients = self.ai_clients
            if ai_clients is None:
                ai_clients = max(bitworld_server_players(root) - int(self.launch_client), 0)
            min_players = ai_clients + int(self.launch_client)
            port = _start_server(
                processes,
                server_binary,
                root / "among_them",
                host=self.host,
                requested_port=self.port,
                seed=self.seed,
                min_players=min_players,
                save_replay_path=self.save_replay_path,
            )

            player_args = [f"--address:{self.host}", f"--port:{port}"]
            if self.ai_gui:
                player_args.append("--gui")
            for player_index in range(ai_clients):
                _start_process(
                    processes,
                    player_binary,
                    root / "among_them" / "players",
                    [*player_args, f"--name:ai{player_index + 1}"],
                )

            if self.launch_client:
                client_args = [f"--address:{self.host}", f"--port:{port}", "--title:Among Them"]
                if self.screen_only:
                    client_args.append("--screen-only")
                _start_process(processes, client_binary, root / "clients", client_args)

            return _wait_for_processes(processes, self.duration)
        finally:
            _stop_processes(processes)


class AmongThemWatchTool(Tool):
    repo_path: str | None = Field(
        default=DEFAULT_BITWORLD_REPO_PATH,
        description="BitWorld checkout path, or package://bitworld to use the installed optional dependency.",
    )
    host: str = DEFAULT_HOST
    browser_host: str = DEFAULT_HOST
    port: int = 0
    seed: int = 0
    ai_clients: int | None = None
    ai_client: str = DEFAULT_AI_CLIENT
    ai_gui: bool = False
    open_browser: bool = True
    compile_sources: bool = True
    duration: float | None = None
    save_replay_path: str | None = None

    def invoke(self, args: dict[str, str]) -> int:
        del args
        root = resolve_bitworld_repo_path(self.repo_path)
        player_source = _normalize_player_source(self.ai_client)
        server_binary = _binary_path(root, "among_them/among_them")
        player_binary = _binary_path(root, player_source)

        if self.compile_sources:
            server_binary = _compile_nim_target(root, "among_them/among_them.nim")
            player_binary = _compile_nim_target(root, player_source)

        processes: list[subprocess.Popen] = []
        try:
            ai_clients = self.ai_clients
            if ai_clients is None:
                ai_clients = bitworld_server_players(root)
            port = _start_server(
                processes,
                server_binary,
                root / "among_them",
                host=self.host,
                requested_port=self.port,
                seed=self.seed,
                min_players=ai_clients,
                save_replay_path=self.save_replay_path,
            )

            player_args = [f"--address:{self.host}", f"--port:{port}"]
            if self.ai_gui:
                player_args.append("--gui")
            for player_index in range(ai_clients):
                _start_process(
                    processes,
                    player_binary,
                    root / "among_them" / "players",
                    [*player_args, f"--name:ai{player_index + 1}"],
                )

            client_server = start_client_server(root)
            try:
                observer_url = client_server.global_client_url(self.browser_host, port)
                console.print(f"[cyan]Launching BitWorld global viewer: {observer_url}[/cyan]")
                if self.open_browser:
                    webbrowser.open(observer_url)

                return _wait_for_processes(processes, self.duration)
            finally:
                client_server.stop()
        finally:
            _stop_processes(processes)


class AmongThemReplayTool(Tool):
    repo_path: str | None = Field(
        default=DEFAULT_BITWORLD_REPO_PATH,
        description="BitWorld checkout path, or package://bitworld to use the installed optional dependency.",
    )
    replay_path: str
    host: str = DEFAULT_HOST
    browser_host: str = DEFAULT_HOST
    port: int = 0
    compile_sources: bool = True
    open_browser: bool = True
    duration: float | None = None

    def invoke(self, args: dict[str, str]) -> int:
        del args
        root = resolve_bitworld_repo_path(self.repo_path)
        server_binary = _binary_path(root, "among_them/among_them")

        if self.compile_sources:
            server_binary = _compile_nim_target(root, "among_them/among_them.nim")

        processes: list[subprocess.Popen] = []
        try:
            port = _start_server(
                processes,
                server_binary,
                root / "among_them",
                host=self.host,
                requested_port=self.port,
                seed=0,
                min_players=1,
                save_replay_path=None,
                load_replay_path=str(Path(self.replay_path).expanduser().resolve()),
            )

            client_server = start_client_server(root)
            try:
                observer_url = client_server.global_client_url(self.browser_host, port)
                console.print(f"[cyan]Launching BitWorld replay viewer: {observer_url}[/cyan]")
                if self.open_browser:
                    webbrowser.open(observer_url)

                return _wait_for_processes(processes, self.duration)
            finally:
                client_server.stop()
        finally:
            _stop_processes(processes)


def play() -> AmongThemPlayTool:
    return AmongThemPlayTool()


def watch() -> AmongThemWatchTool:
    return AmongThemWatchTool()


def replay(*, replay_path: str) -> AmongThemReplayTool:
    return AmongThemReplayTool(replay_path=replay_path)


def train(
    *,
    bitworld_repo_path: str = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str = DEFAULT_BITWORLD_CONFIG_PATH,
    num_envs: int = bitworld_external.DEFAULT_NUM_ENVS,
    total_timesteps: int = bitworld_external.DEFAULT_TOTAL_TIMESTEPS,
    update_epochs: int = bitworld_external.DEFAULT_UPDATE_EPOCHS,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
) -> TrainTool:
    return bitworld_external.train(
        bitworld_repo_path=bitworld_repo_path,
        config_path=config_path,
        num_envs=num_envs,
        total_timesteps=total_timesteps,
        update_epochs=update_epochs,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )


def pufferlib_train(
    *,
    bitworld_repo_path: str = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str = DEFAULT_BITWORLD_CONFIG_PATH,
    num_envs: int = bitworld_external.DEFAULT_NUM_ENVS,
    total_timesteps: int = bitworld_external.DEFAULT_TOTAL_TIMESTEPS,
    update_epochs: int = bitworld_external.DEFAULT_UPDATE_EPOCHS,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
) -> TrainTool:
    return bitworld_external.pufferlib_train(
        bitworld_repo_path=bitworld_repo_path,
        config_path=config_path,
        num_envs=num_envs,
        total_timesteps=total_timesteps,
        update_epochs=update_epochs,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
