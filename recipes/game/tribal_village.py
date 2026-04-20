"""Canonical Tribal Village recipe bridge."""

from __future__ import annotations

import importlib

from metta.common.tool import Tool


def play() -> Tool:
    return importlib.import_module("tribal_village_env.recipe").play()
