import subprocess
import sys
from pathlib import Path


def strip_workspace_sources(pyproject_path: Path) -> None:
    lines = pyproject_path.read_text().splitlines()
    cleaned = [
        line
        for line in lines
        if "workspace" not in line and line.strip() != "[tool.uv.sources]"
    ]
    pyproject_path.write_text("\n".join(cleaned) + "\n")


strip_workspace_sources(Path("cog-cyborg/pyproject.toml"))
strip_workspace_sources(Path("mettagrid-sdk/pyproject.toml"))

subprocess.check_call(
    [
        "uv",
        "pip",
        "install",
        "--python",
        sys.executable,
        "cogames",
        "./mettagrid-sdk",
        "./cog-cyborg",
    ]
)
