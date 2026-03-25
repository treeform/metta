#!/usr/bin/env python3
from __future__ import annotations

import runpy
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "metta/games/tribal_village/assets/scripts"
ENTRYPOINT = SCRIPT_DIR / "generate_assets.py"


def main() -> None:
    sys.path.insert(0, SCRIPT_DIR.as_posix())
    try:
        runpy.run_path(ENTRYPOINT.as_posix(), run_name="__main__")
    finally:
        if sys.path and sys.path[0] == SCRIPT_DIR.as_posix():
            sys.path.pop(0)


if __name__ == "__main__":
    main()
