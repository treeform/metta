import subprocess

import typer
from rich.console import Console

from softmaxwt.app import app
from softmaxwt.isolation.common import IsolatedSession
from softmaxwt.isolation.registry import all_isolation_backends
from softmaxwt.worktree import Worktree, complete_worktree_name, git_root

console = Console()


def _find_sessions(wt: Worktree) -> list[IsolatedSession]:
    sessions: list[IsolatedSession] = []
    for backend in all_isolation_backends():
        sessions.extend(backend.list_sessions(wt.path))
    return sessions


def _has_uncommitted_changes(worktree_path) -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=worktree_path,
    )
    return bool(result.stdout.strip())


def _unpushed_commits(branch: str) -> list[str]:
    """Return list of commit subjects on branch that aren't on its remote tracking branch."""
    result = subprocess.run(
        ["git", "log", "--oneline", f"{branch}@{{upstream}}..{branch}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        # No upstream configured — all commits are unpushed relative to remote.
        # Fall back to showing all commits on the branch.
        return []
    return [line for line in result.stdout.strip().splitlines() if line]


def _is_squash_merged(branch: str) -> bool:
    """Check if branch was squash-merged into main (content already in main even if commits aren't)."""
    # Simulate merging the branch into main; if the resulting tree equals main's tree,
    # all changes from the branch are already incorporated.
    tree_result = subprocess.run(
        ["git", "merge-tree", "--write-tree", "main", branch],
        capture_output=True,
        text=True,
    )
    if tree_result.returncode != 0:
        return False
    merged_tree = tree_result.stdout.strip().splitlines()[0]
    main_tree = subprocess.run(
        ["git", "rev-parse", "main^{tree}"],
        capture_output=True,
        text=True,
    )
    if main_tree.returncode != 0:
        return False
    return merged_tree == main_tree.stdout.strip()


def _unmerged_commits(branch: str) -> list[str]:
    """Return list of commit subjects on branch that aren't on main.

    Detects both regular merges (commit ancestry) and squash-merges (content already in main).
    """
    result = subprocess.run(
        ["git", "log", "--oneline", f"main..{branch}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    commits = [line for line in result.stdout.strip().splitlines() if line]
    if commits and _is_squash_merged(branch):
        return []
    return commits


def _no_upstream(branch: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", f"{branch}@{{upstream}}"],
        capture_output=True,
    )
    return result.returncode != 0


def _print_warnings(wt: Worktree, sessions: list[IsolatedSession]) -> None:
    branch = f"wt/{wt.path.name}"

    if sessions:
        console.print("  [yellow]Active sessions:[/]")
        for s in sessions:
            console.print(f"    - {s.description()}")

    if wt.path.exists():
        if _has_uncommitted_changes(wt.path):
            console.print("  [red]Uncommitted changes in working copy[/]")

    no_upstream = _no_upstream(branch)
    if no_upstream:
        console.print("  [red]Branch has no remote tracking branch (never pushed)[/]")

    unmerged = _unmerged_commits(branch)
    if unmerged:
        console.print(f"  [red]{len(unmerged)} commit(s) not merged to main:[/]")
        for c in unmerged[:5]:
            console.print(f"    - {c}")
        if len(unmerged) > 5:
            console.print(f"    ... and {len(unmerged) - 5} more")

    if not no_upstream:
        unpushed = _unpushed_commits(branch)
        if unpushed:
            console.print(f"  [red]{len(unpushed)} commit(s) not pushed to remote:[/]")
            for c in unpushed[:5]:
                console.print(f"    - {c}")
            if len(unpushed) > 5:
                console.print(f"    ... and {len(unpushed) - 5} more")


def _force_remove_dir(path) -> None:
    """Remove a directory that may contain root-owned files (e.g. from bazel builds)."""
    subprocess.run(["chmod", "-R", "u+w", str(path)], check=False)
    subprocess.run(["rm", "-rf", str(path)], check=False)
    if path.exists():
        raise RuntimeError(
            f"Failed to remove {path} — directory may contain root-owned files. Try: sudo rm -rf " + str(path)
        )


def destroy_worktree(wt: Worktree) -> None:
    """Stop all sessions, remove the worktree, and delete its branch."""
    name = wt.path.name
    branch = f"wt/{name}"

    if wt.path.exists():
        for backend in all_isolation_backends():
            for session in backend.list_sessions(wt.path):
                typer.echo(f"Stopping {session.description()}...")
                session.destroy()

        typer.echo(f"Removing worktree {name}...")
        result = subprocess.run(
            ["git", "worktree", "remove", "--force", str(wt.path)],
            capture_output=True,
        )
        if result.returncode != 0 or wt.path.exists():
            typer.echo("git worktree remove failed, force-cleaning directory...")
            _force_remove_dir(wt.path)
            subprocess.run(["git", "worktree", "prune"], check=True)
    else:
        typer.echo(f"Worktree {name} already removed, pruning...")
        subprocess.run(["git", "worktree", "prune"], check=True)

    result = subprocess.run(["git", "branch", "-D", branch], capture_output=True)
    if result.returncode == 0:
        typer.echo(f"Deleted branch {branch}")


@app.command()
def destroy(
    name: str = typer.Argument(help="Name of the worktree to destroy", autocompletion=complete_worktree_name),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Stop all sessions and remove the worktree."""
    root = git_root()
    worktree_path = root / ".worktrees" / name
    wt = Worktree(path=worktree_path, branch="", head="")

    if not yes:
        sessions = _find_sessions(wt) if wt.path.exists() else []

        console.print(f"About to destroy worktree [bold]{name}[/]:")
        _print_warnings(wt, sessions)
        console.print()

        confirmation = typer.prompt("Type 'yes' to confirm")
        if confirmation != "yes":
            typer.echo("Aborted.")
            raise typer.Exit(1)

    destroy_worktree(wt)
    typer.echo("Done.")
