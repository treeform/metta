from __future__ import annotations

import ast
import re
from importlib.util import find_spec
from pathlib import Path

import pytest

MODULE_PAIRS = [
    ("cogamer.auth", "cogamer_api.auth"),
    ("cogamer.config", "cogamer_api.config"),
    ("cogamer.db", "cogamer_api.db"),
    ("cogamer.ecs", "cogamer_api.ecs"),
    ("cogamer.github", "cogamer_api.github"),
    ("cogamer.models", "cogamer_api.models"),
    ("cogamer.secrets", "cogamer_api.secrets"),
    ("cogamer.api.app", "cogamer_api.api.app"),
    ("cogamer.api.lambda_handler", "cogamer_api.api.lambda_handler"),
    ("cogamer.api.routes", "cogamer_api.api.routes"),
]

PACKAGE_NAME_RE = re.compile(r"\bcogamer_api\b|\bcogamer\b")


def _normalized_module_ast(module_name: str) -> str:
    spec = find_spec(module_name)
    assert spec is not None
    assert spec.origin is not None
    source = Path(spec.origin).read_text()
    normalized_source = PACKAGE_NAME_RE.sub("control_plane_pkg", source)
    return ast.dump(ast.parse(normalized_source), include_attributes=False)


@pytest.mark.parametrize(("cogamer_module", "cogamer_api_module"), MODULE_PAIRS)
def test_control_plane_modules_mirror_cogamer_api(cogamer_module: str, cogamer_api_module: str) -> None:
    assert _normalized_module_ast(cogamer_module) == _normalized_module_ast(cogamer_api_module)
