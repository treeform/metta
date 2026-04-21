"""Upfront Docker daemon checks for dev commands."""

import os
import shutil
import subprocess
import sys

import typer

from metta.setup.utils import error

_IN_DEVCONTAINER = bool(os.environ.get("REMOTE_CONTAINERS") or os.environ.get("CODESPACES"))


def _docker_error(msg: str, *, hint: str | None = None) -> None:
    error(msg)
    if hint:
        error(f"  {hint}")
    raise typer.Exit(1)


def ensure_docker_running(*, hint: str | None = None) -> None:
    """Check that Docker is installed and the daemon is running. Exit with a clear message if not."""
    if not shutil.which("docker"):
        if sys.platform == "darwin":
            _docker_error("Docker not found. Install Docker: https://www.docker.com/get-started/", hint=hint)
        elif _IN_DEVCONTAINER:
            _docker_error("Docker not found. Ensure Docker is available on the host machine.", hint=hint)
        else:
            _docker_error("Docker not found. Install Docker: https://docs.docker.com/engine/install/", hint=hint)
    try:
        result = subprocess.run(["docker", "info"], capture_output=True, timeout=15)
    except subprocess.TimeoutExpired:
        _docker_error("Docker daemon timed out. Check daemon health.", hint=hint)
    if result.returncode != 0:
        if sys.platform == "darwin":
            _docker_error("Docker daemon is not running. Start Docker Desktop and try again.", hint=hint)
        elif _IN_DEVCONTAINER:
            _docker_error("Docker daemon is not running. Start Docker on the host machine.", hint=hint)
        else:
            _docker_error("Docker daemon is not running. Start it first: sudo systemctl start docker", hint=hint)
