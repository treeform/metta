#!/usr/bin/env python3
"""Sync both repos by refreshing the GitHub App token and fetching all branches.

Designed to run from cron every few minutes. Exits silently on success,
prints errors to stderr on failure.
"""

import filecmp
import shutil
import subprocess
import sys
from pathlib import Path

from credentials import ensure_github_token

REPOS = [Path("/home/ubuntu/metta"), Path("/home/ubuntu/cogents")]

DEPLOY_SRC = Path("/home/ubuntu/metta/devops/cogent")
DEPLOY_DST = Path("/home/ubuntu")
DEPLOYED_FILES = [
    "credentials.py",
    "github_auth.py",
    "agent-runner.py",
    "asana_client.py",
    "cron_poller.py",
    "repo-sync.py",
]


def fetch_repos():
    for repo in REPOS:
        if not repo.exists():
            print(f"WARN: repo not found: {repo}", file=sys.stderr)
            continue
        result = subprocess.run(
            ["git", "fetch", "--all", "--prune"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"ERROR fetching {repo.name}: {result.stderr.strip()}", file=sys.stderr)
            continue
        result = subprocess.run(
            ["git", "reset", "--hard", "origin/main"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"ERROR resetting {repo.name}: {result.stderr.strip()}", file=sys.stderr)


def deploy_files():
    """Copy cogent scripts from the repo checkout to their deployed locations.

    Only overwrites when the file has actually changed.
    """
    for name in DEPLOYED_FILES:
        src = DEPLOY_SRC / name
        dst = DEPLOY_DST / name
        if not src.exists():
            continue
        if dst.exists() and filecmp.cmp(src, dst, shallow=False):
            continue
        shutil.copy2(src, dst)
        print(f"deployed: {name}", file=sys.stderr)


def main():
    ensure_github_token()
    fetch_repos()
    deploy_files()


if __name__ == "__main__":
    main()
