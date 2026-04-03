import configparser
import re
import subprocess
from pathlib import Path

import typer

from metta.common.util.fs import get_repo_root

app = typer.Typer(
    help="Codebase management tools.",
    no_args_is_help=True,
)

MARKER_START = "<!-- FOLDER_DIAGRAM_START -->"
MARKER_END = "<!-- FOLDER_DIAGRAM_END -->"


def _parse_folders() -> list[str]:
    repo_root = get_repo_root()
    importlinter_path = repo_root / ".importlinter"

    config = configparser.ConfigParser()
    config.read(importlinter_path)

    folders_section = "importlinter:contract:metta-folders"
    if folders_section not in config:
        raise typer.BadParameter(f"Section '{folders_section}' not found in .importlinter")

    layers_raw = config[folders_section].get("layers", "")
    return [line.strip() for line in layers_raw.strip().split("\n") if line.strip()]


def _generate_mermaid(folders: list[str]) -> str:
    lines = ["```mermaid", "graph TD"]

    short_names = {}
    for folder in folders:
        short = folder.replace("metta.", "")
        short_names[folder] = short

    for folder in folders:
        short = short_names[folder]
        lines.append(f"    {short}[{short}]")

    for i in range(len(folders) - 1):
        upper = short_names[folders[i]]
        lower = short_names[folders[i + 1]]
        lines.append(f"    {upper} --> {lower}")

    lines.append("```\n")
    return "\n".join(lines)


@app.command("generate-folder-diagram")
def generate_folder_diagram(
    print_only: bool = typer.Option(False, "--print", help="Print diagram without updating README"),
):
    """Generate folder hierarchy diagram from .importlinter and update README.md."""
    repo_root = get_repo_root()
    readme_path = repo_root / "README.md"

    folders = _parse_folders()
    mermaid = _generate_mermaid(folders)

    if print_only:
        typer.echo(mermaid)
        raise typer.Exit(0)

    content = readme_path.read_text()

    if MARKER_START not in content:
        typer.echo(f"Marker '{MARKER_START}' not found in README.md")
        typer.echo("Add the following to README.md where you want the diagram:")
        typer.echo(f"\n{MARKER_START}\n{MARKER_END}")
        raise typer.Exit(1)

    pattern = re.compile(
        rf"{re.escape(MARKER_START)}.*?{re.escape(MARKER_END)}",
        re.DOTALL,
    )

    replacement = f"{MARKER_START}\n\n{mermaid}\n{MARKER_END}"
    new_content = pattern.sub(replacement, content)

    if new_content != content:
        readme_path.write_text(new_content)
        typer.echo("Updated README.md with folder diagram")
    else:
        typer.echo("README.md already up to date")


def _find_agents_md_files(repo_root: Path) -> list[Path]:
    """Find all tracked AGENTS.md files via git."""
    result = subprocess.run(
        ["git", "ls-files", "AGENTS.md", "**/AGENTS.md"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return [repo_root / line for line in result.stdout.splitlines() if line]


@app.command("symlink-claude-md")
def symlink_claude_md(
    check: bool = typer.Option(False, "--check", help="Check symlinks exist without creating them"),
) -> None:
    """Create CLAUDE.md symlinks pointing to AGENTS.md for each tracked AGENTS.md."""
    repo_root = get_repo_root()
    agents_files = _find_agents_md_files(repo_root)

    missing: list[Path] = []
    broken: list[Path] = []
    for agents_path in agents_files:
        claude_path = agents_path.parent / "CLAUDE.md"
        if claude_path.is_symlink():
            if claude_path.resolve() == agents_path.resolve():
                continue
            # Broken or wrong symlink - remove it so we can recreate
            claude_path.unlink()
            missing.append(claude_path.relative_to(repo_root))
            continue
        if claude_path.exists():
            broken.append(claude_path.relative_to(repo_root))
            continue
        missing.append(claude_path.relative_to(repo_root))

    if check:
        if missing:
            typer.echo("Missing CLAUDE.md symlinks:")
            for p in missing:
                typer.echo(f"  {p}")
        if broken:
            typer.echo("CLAUDE.md exists but is not a symlink to AGENTS.md:")
            for p in broken:
                typer.echo(f"  {p}")
        if missing or broken:
            typer.echo("\nRun 'metta codebase symlink-claude-md' to fix.")
            raise typer.Exit(1)
        typer.echo("All CLAUDE.md symlinks OK")
        return

    for p in missing:
        (repo_root / p).symlink_to("AGENTS.md")
        typer.echo(f"  {p} -> AGENTS.md")

    if missing:
        typer.echo(f"Created {len(missing)} symlink(s)")
    elif not broken:
        typer.echo("All CLAUDE.md symlinks already in place")

    if broken:
        for p in broken:
            typer.echo(f"  skip {p} (non-symlink file exists)")
        raise typer.Exit(1)
