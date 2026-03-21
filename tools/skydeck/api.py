#!/usr/bin/env -S uv run
"""Skydeck API - provides schema extraction and tool discovery for external tools.

Usage:
    # Get schema for a tool
    uv run ./tools/skydeck/api.py schema arena.train

    # List all known train tools
    uv run ./tools/skydeck/api.py tools
"""

from __future__ import annotations

import importlib
import inspect
import json
import os
import sys
import warnings
from contextlib import redirect_stdout, suppress
from pathlib import Path
from typing import Any, Iterator

from pydantic import BaseModel

from metta.common.tool.schema import extract_schema

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
warnings.filterwarnings("ignore", message=".*Redirects are currently not supported.*")

# Tool function names to look for in recipe modules
TOOL_NAMES = ("train", "evaluate", "play", "replay")


def resolve_to_model_class(import_path: str) -> type[BaseModel] | None:
    """Resolve an import path to a Pydantic model class."""
    if "." not in import_path:
        return None

    module_path, symbol = import_path.rsplit(".", 1)
    obj: object | None = None
    with redirect_stdout(sys.stderr), suppress(ImportError, AttributeError):
        obj = getattr(importlib.import_module(module_path), symbol)
    if obj is None:
        with redirect_stdout(sys.stderr), suppress(ImportError):
            from metta.common.tool.tool_path import resolve_and_load_tool_maker  # noqa: PLC0415

            obj = resolve_and_load_tool_maker(import_path)
    if inspect.isclass(obj) and issubclass(obj, BaseModel):
        return obj

    if not callable(obj):
        return None

    with redirect_stdout(sys.stderr), suppress(Exception):
        result = obj()
        if isinstance(result, BaseModel):
            return type(result)
    return None


def get_schema(import_path: str) -> dict[str, Any]:
    """Get schema for a tool/config path. Returns {"schema": ...} or {"invalid_keys": [...]}."""
    model_class = resolve_to_model_class(import_path)
    if model_class is None:
        return {"invalid_keys": [import_path]}
    with suppress(Exception):
        return {"schema": extract_schema(model_class)}
    return {"invalid_keys": [import_path]}


def _iter_recipe_modules() -> Iterator[str]:
    try:
        import recipes  # noqa: PLC0415
    except ImportError:
        return

    recipes_file = getattr(recipes, "__file__", None)
    if recipes_file is None:
        return

    recipes_path = Path(recipes_file).parent
    for base_module, base_path in (
        ("recipes.experiment", recipes_path / "experiment"),
        ("recipes.prod", recipes_path / "prod"),
    ):
        if not base_path.exists():
            continue
        for py_file in base_path.rglob("*.py"):
            if py_file.name.startswith("_"):
                continue
            rel_path = py_file.relative_to(base_path).with_suffix("")
            yield f"{base_module}.{'.'.join(rel_path.parts)}"


def discover_recipe_tools() -> dict[str, str]:
    """Discover all tool functions in recipes modules.

    Scans recipes.experiment and recipes.prod for modules containing
    train, evaluate, play, or replay functions.

    Returns:
        Dict mapping tool paths to their Tool class name, e.g.:
        {"recipes.experiment.arena.train": "TrainTool", ...}
    """
    tools: dict[str, str] = {}
    for module_path in _iter_recipe_modules():
        with redirect_stdout(sys.stderr), suppress(Exception):
            module = importlib.import_module(module_path)
            for tool_name in TOOL_NAMES:
                tool_maker = getattr(module, tool_name, None)
                if callable(tool_maker):
                    tool_type = "Unknown"
                    with redirect_stdout(sys.stderr), suppress(Exception):
                        tool_type = type(tool_maker()).__name__
                    tools[f"{module_path}.{tool_name}"] = tool_type
    return dict(sorted(tools.items()))


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage:", file=sys.stderr)
        print("  api.py schema <import_path>  - Get schema for a tool", file=sys.stderr)
        print("  api.py tools                 - List all known tools", file=sys.stderr)
        return 1

    command = sys.argv[1]

    if command == "schema":
        if len(sys.argv) < 3:
            print("Usage: api.py schema <import_path>", file=sys.stderr)
            return 1
        import_path = sys.argv[2]
        output = get_schema(import_path)
        print(json.dumps(output, indent=2, default=str))

    elif command == "tools":
        tools = discover_recipe_tools()
        print(json.dumps({"tools": tools}, indent=2))

    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
