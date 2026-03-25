from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest


def _load_agent_runner_module():
    module_path = Path(__file__).resolve().parents[3] / "devops" / "cogent" / "agent-runner.py"
    # Replicate sys.path[0] that Python sets when running a script directly —
    # agent-runner.py uses bare imports for sibling modules (credentials, etc.)
    cogent_dir = str(module_path.parent)
    if cogent_dir not in sys.path:
        sys.path.insert(0, cogent_dir)
    spec = importlib.util.spec_from_file_location("cogent_agent_runner", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _prepare_runner(monkeypatch, tmp_path):  # noqa: ANN001
    runner = _load_agent_runner_module()

    metta_dir = tmp_path / "metta"
    cogents_dir = tmp_path / "cogents"
    worktree_base = tmp_path / "worktrees"
    log_dir = tmp_path / "logs"
    for path in (metta_dir, cogents_dir, worktree_base, log_dir):
        path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(runner, "METTA_DIR", metta_dir)
    monkeypatch.setattr(runner, "COGENTS_DIR", cogents_dir)
    monkeypatch.setattr(runner, "WORKTREE_BASE", worktree_base)
    monkeypatch.setattr(runner, "LOG_DIR", log_dir)
    monkeypatch.setattr(runner, "prune_worktrees", lambda: None)
    monkeypatch.setattr(runner, "load_credentials", lambda: None)
    monkeypatch.setattr(runner, "ensure_github_token", lambda force_refresh=False: "token")
    monkeypatch.setattr(runner, "refresh_github_token_for_git", lambda force_refresh=False: True)
    monkeypatch.setattr(runner, "resolve_branch", lambda repo_dir, branch: branch)  # noqa: ARG005
    monkeypatch.setattr(
        runner,
        "create_worktree",
        lambda repo_dir, branch, run_dir, name: (run_dir / name),  # noqa: ARG005
    )
    monkeypatch.setattr(runner, "remove_worktree", lambda repo_dir, wt_path: None)  # noqa: ARG005
    monkeypatch.setattr(runner, "read_content", lambda *args, **kwargs: ("prompt", "label"))  # noqa: ARG005
    monkeypatch.setattr(
        runner,
        "run_agent",
        lambda content, timeout_min, agent, cwd: subprocess.CompletedProcess(  # noqa: ARG005
            args=["agent"],
            returncode=0,
            stdout="ok",
            stderr="",
        ),
    )
    return runner, log_dir


def test_resolve_skill_file_prefers_metta_skill(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    metta_wt = tmp_path / "metta-wt"
    cogents_wt = tmp_path / "cogents-wt"
    metta_skill = metta_wt / "skills" / "example.skill"
    shared_skill = cogents_wt / "skills" / "shared.skill"
    metta_skill.mkdir(parents=True)
    shared_skill.mkdir(parents=True)
    (metta_skill / "SKILL.md").write_text("local skill\n")
    (shared_skill / "SKILL.md").write_text("shared skill\n")

    path = runner.resolve_skill_file("example.skill", metta_wt, cogents_wt)

    assert path == metta_skill / "SKILL.md"


def test_resolve_skill_file_falls_back_to_shared_skill(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    metta_wt = tmp_path / "metta-wt"
    cogents_wt = tmp_path / "cogents-wt"
    shared_skill = cogents_wt / "skills" / "shared.skill"
    shared_skill.mkdir(parents=True)
    (shared_skill / "SKILL.md").write_text("shared skill\n")

    path = runner.resolve_skill_file("shared.skill", metta_wt, cogents_wt)

    assert path == shared_skill / "SKILL.md"


def test_resolve_skill_file_falls_back_to_legacy_skill(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    metta_wt = tmp_path / "metta-wt"
    cogents_wt = tmp_path / "cogents-wt"
    legacy_skill = cogents_wt / "src" / "mind" / "skills" / "legacy.skill"
    legacy_skill.mkdir(parents=True)
    (legacy_skill / "SKILL.md").write_text("legacy skill\n")

    path = runner.resolve_skill_file("legacy.skill", metta_wt, cogents_wt)

    assert path == legacy_skill / "SKILL.md"


def test_resolve_skill_file_prefers_metta_on_duplicate_definitions(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    metta_wt = tmp_path / "metta-wt"
    cogents_wt = tmp_path / "cogents-wt"
    metta_skill = metta_wt / "skills" / "duplicate.skill"
    shared_skill = cogents_wt / "skills" / "duplicate.skill"
    legacy_skill = cogents_wt / "src" / "mind" / "skills" / "duplicate.skill"
    for skill_dir in (metta_skill, shared_skill, legacy_skill):
        skill_dir.mkdir(parents=True)
    (metta_skill / "SKILL.md").write_text("metta skill\n")
    (shared_skill / "SKILL.md").write_text("shared skill\n")
    (legacy_skill / "SKILL.md").write_text("legacy skill\n")

    path = runner.resolve_skill_file("duplicate.skill", metta_wt, cogents_wt)

    assert path == metta_skill / "SKILL.md"


def test_main_returns_nonzero_when_push_fails(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)

    def fake_subprocess_run(cmd, **kwargs):  # noqa: ANN001
        if cmd[:2] == ["git", "log"]:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="a1b2c3\n", stderr="")
        if cmd[:2] == ["git", "push"]:
            return subprocess.CompletedProcess(args=cmd, returncode=1, stdout="", stderr="push rejected")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(runner.subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(sys, "argv", ["agent-runner.py", "--branch", "main", "--prompt-text", "hello"])

    with pytest.raises(SystemExit) as exc_info:
        runner.main()

    assert exc_info.value.code == 1


def test_main_returns_nonzero_and_logs_timeout(monkeypatch, tmp_path) -> None:
    runner, log_dir = _prepare_runner(monkeypatch, tmp_path)

    def _timeout(*args, **kwargs):  # noqa: ANN001,ARG001
        raise subprocess.TimeoutExpired(cmd=["agent"], timeout=60)

    def fake_subprocess_run(cmd, **kwargs):  # noqa: ANN001
        if cmd[:2] == ["git", "log"]:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(runner, "run_agent", _timeout)
    monkeypatch.setattr(runner.subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(sys, "argv", ["agent-runner.py", "--branch", "main", "--prompt-text", "hello"])

    with pytest.raises(SystemExit) as exc_info:
        runner.main()

    assert exc_info.value.code == 1
    log_files = list(log_dir.glob("*.log"))
    assert len(log_files) == 1
    assert "TIMEOUT: codex exceeded 60 minute limit" in log_files[0].read_text()


def test_build_agent_env_excludes_sensitive_vars(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("HOME", "/home/ubuntu")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("ASANA_TOKEN", "secret")
    monkeypatch.setenv("AGENT_GITHUB_APP_PRIVATE_KEY", "secret")

    env = runner.build_agent_env()

    assert env["PATH"] == "/usr/bin"
    assert env["HOME"] == "/home/ubuntu"
    assert env["AWS_REGION"] == "us-east-1"
    assert "ASANA_TOKEN" not in env
    assert "AGENT_GITHUB_APP_PRIVATE_KEY" not in env


def test_build_agent_env_includes_allowed_agent_credentials(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    monkeypatch.setenv("WANDB_API_KEY", "wandb-secret")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("GH_TOKEN", "gh-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-secret")

    env = runner.build_agent_env()

    assert env["WANDB_API_KEY"] == "wandb-secret"
    assert env["GITHUB_TOKEN"] == "github-secret"
    assert env["GH_TOKEN"] == "gh-secret"
    assert env["OPENAI_API_KEY"] == "openai-secret"


def test_build_agent_env_mirrors_github_token_to_gh_token(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.delenv("GH_TOKEN", raising=False)

    env = runner.build_agent_env()

    assert env["GITHUB_TOKEN"] == "github-secret"
    assert env["GH_TOKEN"] == "github-secret"


def test_build_agent_env_keeps_explicit_gh_token(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("GH_TOKEN", "explicit-gh-secret")

    env = runner.build_agent_env()

    assert env["GITHUB_TOKEN"] == "github-secret"
    assert env["GH_TOKEN"] == "explicit-gh-secret"


def test_redact_sensitive_text_masks_secret_lines(monkeypatch, tmp_path) -> None:
    runner, _ = _prepare_runner(monkeypatch, tmp_path)
    text = (
        "ASANA_TOKEN=abc123\nGITHUB_TOKEN=ghs_123\nAGENT_GITHUB_APP_PRIVATE_KEY=private-key-placeholder\nnormal line\n"
    )

    redacted = runner.redact_sensitive_text(text)

    assert "ASANA_TOKEN=<redacted>" in redacted
    assert "GITHUB_TOKEN=<redacted>" in redacted
    assert "AGENT_GITHUB_APP_PRIVATE_KEY=<redacted>" in redacted
    assert "private-key-placeholder" not in redacted
    assert "normal line" in redacted


def test_refresh_github_token_for_git_falls_back_for_legacy_credentials_module(monkeypatch) -> None:
    runner = _load_agent_runner_module()

    monkeypatch.delattr(runner.credentials_module, "ensure_github_token", raising=False)
    monkeypatch.delattr(runner.credentials_module, "refresh_github_token_for_git", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    requested_keys: list[list[str] | None] = []

    def fake_load_credentials(keys: list[str] | None = None) -> None:
        requested_keys.append(keys)
        runner.os.environ["AGENT_GITHUB_APP_ID"] = "app-id"
        runner.os.environ["AGENT_GITHUB_APP_PRIVATE_KEY"] = "private-key"

    monkeypatch.setattr(runner, "load_credentials", fake_load_credentials)
    monkeypatch.setattr(runner.jwt, "encode", lambda payload, key, algorithm: "signed-jwt")  # noqa: ARG005

    class _Response:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

    responses = iter(
        [
            _Response(b'[{"id": 123}]'),
            _Response(b'{"token": "fresh-token"}'),
        ]
    )
    monkeypatch.setattr(runner.urllib.request, "urlopen", lambda req: next(responses))  # noqa: ARG005

    ok = runner.refresh_github_token_for_git(force_refresh=True)

    assert ok is True
    assert requested_keys == [["AGENT_GITHUB_APP_ID", "AGENT_GITHUB_APP_PRIVATE_KEY"]]
    assert runner.os.environ["GITHUB_TOKEN"] == "fresh-token"
