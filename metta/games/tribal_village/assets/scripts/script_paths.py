#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPTS_DIR.parent
REPO_ROOT = SCRIPTS_DIR.parents[4]
DATA_DIR = REPO_ROOT / "packages/mettagrid/nim/mettascope/data"
PROMPTS_DIR = ASSETS_DIR / "prompts"


def script_path(name: str) -> Path:
    return SCRIPTS_DIR / name
