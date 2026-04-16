#!/usr/bin/env -S uv run python
"""Run v2 seed manually. Normally runs automatically on round runner startup.

Usage:
    uv run python app_backend/scripts/seed_v2.py
"""

from __future__ import annotations

import asyncio
import logging

from metta.app_backend.v2.seed import seed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    asyncio.run(seed())


if __name__ == "__main__":
    main()
