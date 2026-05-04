#!/usr/bin/env python3
"""Cogent agent runner — executes a skill or prompt via an AI agent CLI on a target branch.

Each run creates isolated git worktrees for both repos so multiple runs can
execute concurrently on different branches without interfering with each other.
Worktrees are cleaned up in a finally block, and stale worktrees from crashed
runs are pruned at startup.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import credentials as credentials_module
import jwt
from credentials import load_credentials

METTA_DIR = Path("/home/ubuntu/metta")

sys.path.insert(0, str(METTA_DIR))
from metta.setup.cogents_sync import merged_skill_dirs, runtime_skill_source_roots  # noqa: E402, I001

COGENTS_DIR = Path("/home/ubuntu/cogents")
WORKTREE_BASE = Path("/home/ubuntu/.agent/worktrees")
LOG_DIR = Path.home() / ".agent/logs"
DEFAULT_TIMEOUT_MIN = 60

_ALLOWED_AGENT_ENV = {
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "NO_COLOR",
    "PATH",
    "PWD",
    "SHELL",
    "TERM",
    "TZ",
    "USER",
    "AWS_REGION",
    "AWS_DEFAULT_REGION",
    "CLAUDE_CODE_USE_BEDROCK",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "OPENAI_API_KEY",
    "WANDB_API_KEY",
}

_SENSITIVE_TEXT_PATTERNS = [
    re.compile(
        r"(?P<key>[A-Z0-9_]*(TOKEN|SECRET|PASSWORD|PRIVATE_KEY|API_KEY|ACCESS_KEY|SESSION|COOKIE|AUTH|BEARER)[A-Z0-9_]*)=[^\s]+",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?P<key>[A-Z0-9_]*(GITHUB|ASANA|OPENAI|WANDB|DISCORD)[A-Z0-9_]*)=[^\s]+",
        re.IGNORECASE,
    ),
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
        re.DOTALL,
    ),
]

_GITHUB_APP_CREDENTIAL_KEYS = ["AGENT_GITHUB_APP_ID", "AGENT_GITHUB_APP_PRIVATE_KEY"]


def build_agent_env() -> dict[str, str]:
    """Pass the minimal environment needed by the agent process."""
    env: dict[str, str] = {}
    for key in _ALLOWED_AGENT_ENV:
        value = os.environ.get(key)
        if value is not None:
            env[key] = value
    if "GITHUB_TOKEN" in env and "GH_TOKEN" not in env:
        env["GH_TOKEN"] = env["GITHUB_TOKEN"]
    return env


def redact_sensitive_text(text: str) -> str:
    """Best-effort secret scrubbing before writing run logs."""
    redacted = text
    for pattern in _SENSITIVE_TEXT_PATTERNS:
        if "key" in pattern.groupindex:
            redacted = pattern.sub(lambda m: f"{m.group('key')}=<redacted>", redacted)
        else:
            redacted = pattern.sub("<redacted-private-key>", redacted)
    return redacted


def _generate_github_token_legacy() -> str:
    """Mint a GitHub App installation token using env credentials.

    This legacy path is used only during first-rollout windows when the
    deployed credentials.py predates shared GitHub helper functions.
    """
    app_id = os.environ["AGENT_GITHUB_APP_ID"]
    private_key = os.environ["AGENT_GITHUB_APP_PRIVATE_KEY"]

    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 600, "iss": app_id}
    encoded = jwt.encode(payload, private_key, algorithm="RS256")

    req = urllib.request.Request(
        "https://api.github.com/app/installations",
        headers={"Authorization": f"Bearer {encoded}", "Accept": "application/vnd.github+json"},
    )
    installations = json.loads(urllib.request.urlopen(req).read())
    if not installations:
        raise RuntimeError("GitHub App has no installations")
    install_id = installations[0]["id"]

    req = urllib.request.Request(
        f"https://api.github.com/app/installations/{install_id}/access_tokens",
        method="POST",
        headers={"Authorization": f"Bearer {encoded}", "Accept": "application/vnd.github+json"},
    )
    return json.loads(urllib.request.urlopen(req).read())["token"]


def ensure_github_token(*, force_refresh: bool = False) -> str:
    ensure = getattr(credentials_module, "ensure_github_token", None)
    if ensure is not None:
        return ensure(force_refresh=force_refresh)

    load_credentials(_GITHUB_APP_CREDENTIAL_KEYS)
    token = _generate_github_token_legacy()
    os.environ["GITHUB_TOKEN"] = token
    return token


def refresh_github_token_for_git(*, force_refresh: bool = False) -> bool:
    refresh = getattr(credentials_module, "refresh_github_token_for_git", None)
    if refresh is not None:
        return refresh(force_refresh=force_refresh)
    try:
        ensure_github_token(force_refresh=force_refresh)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Worktree management
# ---------------------------------------------------------------------------


def _rmtree_force(path: Path):
    """Remove a directory tree, handling read-only dirs (e.g. Bazel output)."""

    def _on_error(func, fpath, _exc_info):
        p = Path(fpath)
        # For scandir/listdir failures, the dir itself needs +rx.
        # For unlink/rmdir failures, the parent needs +w.
        if p.is_dir():
            p.chmod(p.stat().st_mode | 0o700)
        p.parent.chmod(p.parent.stat().st_mode | 0o700)
        func(fpath)

    shutil.rmtree(path, onerror=_on_error)


def prune_worktrees():
    """Remove stale worktrees from crashed runs. Safe to call concurrently."""
    for repo_dir in (METTA_DIR, COGENTS_DIR):
        subprocess.run(["git", "worktree", "prune"], cwd=repo_dir, capture_output=True)

    if not WORKTREE_BASE.exists():
        return
    for entry in WORKTREE_BASE.iterdir():
        if not entry.is_dir():
            continue
        pid_file = entry / ".cogent_pid"
        if not pid_file.exists():
            _rmtree_force(entry)
            continue
        pid = int(pid_file.read_text().strip())
        if not _pid_alive(pid):
            _rmtree_force(entry)


def _pid_alive(pid: int) -> bool:
    """Check if a process is running (UNIX only)."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def resolve_branch(repo_dir: Path, branch: str) -> str:
    """Resolve branch to a remote ref, returning 'main' as fallback for cogents."""
    result = subprocess.run(
        ["git", "rev-parse", "--verify", f"origin/{branch}"],
        cwd=repo_dir,
        capture_output=True,
    )
    if result.returncode != 0:
        return "main"
    return branch


def create_worktree(repo_dir: Path, branch: str, run_dir: Path, name: str) -> Path:
    """Create a git worktree for a branch. Returns the worktree path."""
    wt_path = run_dir / name
    ref = f"origin/{branch}"
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(wt_path), ref],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    return wt_path


def remove_worktree(repo_dir: Path, wt_path: Path):
    """Remove a worktree and its directory."""
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(wt_path)],
        cwd=repo_dir,
        capture_output=True,
    )
    if wt_path.exists():
        _rmtree_force(wt_path)


# ---------------------------------------------------------------------------
# Content reading
# ---------------------------------------------------------------------------


def _read_required_text(path: Path, error_label: str) -> str:
    if not path.exists():
        print(f"ERROR: {error_label} not found: {path}", file=sys.stderr)
        sys.exit(1)
    return path.read_text()


def resolve_skill_file(skill: str, metta_wt: Path, cogents_wt: Path) -> Path:
    skill_roots = runtime_skill_source_roots(metta_wt, cogents_wt)
    try:
        return merged_skill_dirs(skill_roots)[skill] / "SKILL.md"
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyError:
        looked_in = ", ".join(str(root / skill / "SKILL.md") for root in skill_roots)
        print(f"ERROR: Skill file not found for {skill}. Looked in: {looked_in}", file=sys.stderr)
        sys.exit(1)


def read_content(
    skill: str | None, prompt: str | None, prompt_text: str | None, cogents_wt: Path, metta_wt: Path
) -> tuple[str, str]:
    """Read skill and/or prompt content. Returns (content, label).

    Skills resolve from metta first, then shared cogents skills, then legacy
    cogents runtime markdown skills. Prompts are read from the metta worktree
    (branch-specific). Both can be provided together — skill content comes
    first, prompt content is appended as additional context.
    """
    parts: list[str] = []
    label_parts: list[str] = []

    if skill:
        path = resolve_skill_file(skill, metta_wt, cogents_wt)
        parts.append(_read_required_text(path, "Skill file"))
        label_parts.append(f"skill-{skill}")

    if prompt:
        prompt_dir = metta_wt / "devops" / "cogent" / "prompts"
        path = prompt_dir / prompt
        parts.append(_read_required_text(path, "Prompt file"))
        label_parts.append(f"prompt-{Path(prompt).stem}")

    if prompt_text:
        parts.append(prompt_text)
        if not label_parts:
            label_parts.append("inline-prompt")

    return "\n\n".join(parts), "-".join(label_parts)


# ---------------------------------------------------------------------------
# Agent invocation
# ---------------------------------------------------------------------------

AGENT_COMMANDS = {
    "claude": ["claude", "-p", "--verbose", "--dangerously-skip-permissions"],
    "codex": ["codex", "exec", "--dangerously-bypass-approvals-and-sandbox", "-"],
}


def run_agent(content: str, timeout_min: int, agent: str, cwd: Path) -> subprocess.CompletedProcess:
    """Invoke the chosen agent CLI with the given content piped via stdin."""
    cmd = AGENT_COMMANDS[agent]
    env = build_agent_env()
    return subprocess.run(
        cmd,
        input=content,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_min * 60,
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="Cogent agent runner")
    parser.add_argument("--branch", required=True, help="Git branch to check out")
    parser.add_argument("--skill", help="Skill name (reads from metta/skills or cogents/skills)")
    parser.add_argument("--prompt", help="Prompt path (reads from devops/cogent/prompts/<path> in metta repo)")
    parser.add_argument("--prompt-text", help="Raw prompt text (used by poller for inline branch job prompts)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_MIN, help="Timeout in minutes (default: 60)")
    parser.add_argument(
        "--agent", choices=list(AGENT_COMMANDS), default="codex", help="Agent CLI to use (default: codex)"
    )
    parser.add_argument("--asana-task-id", help="Asana task GID — post results back as a comment on completion")
    parser.add_argument("--create-branch", help="Create a new branch with this name off --branch before running")
    args = parser.parse_args()

    if not args.skill and not args.prompt and not args.prompt_text:
        parser.error("At least one of --skill, --prompt, or --prompt-text is required")

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    WORKTREE_BASE.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    run_id = f"{timestamp}-{uuid.uuid4().hex[:8]}"
    run_dir = WORKTREE_BASE / run_id

    print(f"[cogent] branch={args.branch} agent={args.agent} timeout={args.timeout}m run={run_id}")

    prune_worktrees()

    load_credentials()

    print("[cogent] Refreshing GitHub token...")
    ensure_github_token()

    # Write PID file so stale worktree cleanup can detect crashed runs
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / ".cogent_pid").write_text(str(os.getpid()))

    metta_wt = None
    cogents_wt = None
    push_branch = args.branch
    exit_code = 1

    try:
        print(f"[cogent] Creating metta worktree for {args.branch}...")
        metta_wt = create_worktree(METTA_DIR, args.branch, run_dir, "metta")

        push_branch = args.create_branch or args.branch
        checkout_cmd = ["git", "checkout", "-B", push_branch]
        if args.create_branch:
            print(f"[cogent] Creating branch {push_branch}...")
        else:
            checkout_cmd.append(f"origin/{args.branch}")
        subprocess.run(
            checkout_cmd,
            cwd=metta_wt,
            check=True,
            capture_output=True,
        )

        cogents_branch = resolve_branch(COGENTS_DIR, args.branch)
        print(f"[cogent] Creating cogents worktree for {cogents_branch}...")
        cogents_wt = create_worktree(COGENTS_DIR, cogents_branch, run_dir, "cogents")

        content, label = read_content(args.skill, args.prompt, args.prompt_text, cogents_wt, metta_wt)
        log_path = LOG_DIR / f"{timestamp}-{label}.log"

        print(f"[cogent] Running {args.agent} ({len(content)} chars)...")
        try:
            result = run_agent(content, args.timeout, args.agent, cwd=metta_wt)
        except subprocess.TimeoutExpired:
            msg = f"TIMEOUT: {args.agent} exceeded {args.timeout} minute limit"
            print(f"[cogent] {msg}", file=sys.stderr)
            log_path.write_text(msg + "\n")
            log_path.chmod(0o600)
            exit_code = 1
        else:
            stdout = redact_sensitive_text(result.stdout)
            stderr = redact_sensitive_text(result.stderr)
            output = f"=== STDOUT ===\n{stdout}\n\n=== STDERR ===\n{stderr}\n\n=== EXIT CODE: {result.returncode} ===\n"
            log_path.write_text(output)
            log_path.chmod(0o600)
            print(f"[cogent] Done. exit_code={result.returncode} log={log_path}")

            if args.asana_task_id:
                print(f"===AGENT_RESULT_START===\n{result.stdout}\n===AGENT_RESULT_END===")

            exit_code = result.returncode

    finally:
        if metta_wt:
            has_commits = subprocess.run(
                ["git", "log", f"origin/{args.branch}..HEAD", "--oneline"],
                cwd=metta_wt,
                capture_output=True,
                text=True,
            )
            if has_commits.returncode == 0 and has_commits.stdout.strip():
                print(f"[cogent] Pushing branch {push_branch}...")
                if not refresh_github_token_for_git(force_refresh=True):
                    print(
                        "[cogent] WARN: token refresh failed before push; attempting push with existing credentials",
                        file=sys.stderr,
                    )
                push_result = subprocess.run(
                    ["git", "push", "-u", "origin", push_branch],
                    cwd=metta_wt,
                    capture_output=True,
                    text=True,
                )
                if push_result.returncode != 0:
                    print(
                        f"[cogent] ERROR: push failed for {push_branch}: {push_result.stderr.strip()}",
                        file=sys.stderr,
                    )
                    exit_code = 1

        print(f"[cogent] Cleaning up worktrees for {run_id}...")
        if metta_wt:
            remove_worktree(METTA_DIR, metta_wt)
        if cogents_wt:
            remove_worktree(COGENTS_DIR, cogents_wt)
        if run_dir.exists():
            _rmtree_force(run_dir)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
