from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

import pytest


def _load_launcher_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "launch_amongthem_cyborg_llm_observer.py"
    spec = importlib.util.spec_from_file_location("launch_amongthem_cyborg_llm_observer", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_apply_tailscale_address_rejects_empty_ip_output(monkeypatch) -> None:
    launcher = _load_launcher_module()
    args = argparse.Namespace(tailscale=True, host="0.0.0.0", browser_host="localhost")

    monkeypatch.setattr(launcher.subprocess, "check_output", lambda _cmd, text: "\n")

    with pytest.raises(RuntimeError, match="No Tailscale IPv4 address found"):
        launcher._apply_tailscale_address(args)


def test_apply_tailscale_address_uses_first_tailscale_ip(monkeypatch) -> None:
    launcher = _load_launcher_module()
    args = argparse.Namespace(tailscale=True, host="0.0.0.0", browser_host="localhost")

    monkeypatch.setattr(launcher.subprocess, "check_output", lambda _cmd, text: "100.64.0.1\n100.64.0.2\n")

    launcher._apply_tailscale_address(args)

    assert args.host == "100.64.0.1"
    assert args.browser_host == "100.64.0.1"
