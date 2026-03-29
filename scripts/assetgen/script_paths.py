#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent
DATA_DIR = REPO_ROOT / "packages" / "mettagrid" / "nim" / "mettascope" / "data"
DEFAULT_PROMPTS = REPO_ROOT / "metta" / "games" / "overcooked" / "assets" / "prompts" / "assets.tsv"


def script_path(name: str) -> Path:
    return SCRIPTS_DIR / name
