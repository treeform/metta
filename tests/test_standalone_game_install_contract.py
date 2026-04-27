from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from cogames.standalone_games import STANDALONE_GAMES

REPO_ROOT = Path(__file__).resolve().parents[1]
BITWORLD_SOURCE = {
    "git": "https://github.com/Metta-AI/bitworld.git",
    "rev": "55faef03c49ba521813a0eae950c1daf8fd791b7",
}
COGAMES_NON_STANDALONE_EXTRAS = {"bitworld", "neural", "test"}
METTA_NON_STANDALONE_EXTRAS = {"bitworld", "mamba", "public-envs"}


def _load_pyproject(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_cogames_pyproject_matches_standalone_game_manifest() -> None:
    pyproject = _load_pyproject(REPO_ROOT / "packages" / "cogames" / "pyproject.toml")
    optional_dependencies = pyproject["project"]["optional-dependencies"]
    uv_sources = pyproject["tool"]["uv"]["sources"]
    expected_standalone_extras = {name: [install.package_name] for name, install in STANDALONE_GAMES.items()}
    actual_standalone_extras = {
        name: dependencies
        for name, dependencies in optional_dependencies.items()
        if name not in COGAMES_NON_STANDALONE_EXTRAS
    }
    expected_standalone_sources = {
        install.package_name: install.source.model_dump(mode="python", exclude_none=True)
        for install in STANDALONE_GAMES.values()
    }

    assert actual_standalone_extras == expected_standalone_extras
    actual_standalone_packages = set()
    for name, dependencies in actual_standalone_extras.items():
        assert dependencies, f"Standalone extra '{name}' has empty dependency list"
        actual_standalone_packages.add(dependencies[0])
    missing_sources = actual_standalone_packages - uv_sources.keys()
    assert not missing_sources, f"Standalone packages missing from tool.uv.sources: {sorted(missing_sources)}"
    actual_standalone_sources = {package_name: uv_sources[package_name] for package_name in actual_standalone_packages}
    assert actual_standalone_sources == expected_standalone_sources


def test_cogames_test_extra_excludes_standalone_games() -> None:
    pyproject = _load_pyproject(REPO_ROOT / "packages" / "cogames" / "pyproject.toml")
    optional_dependencies = pyproject["project"]["optional-dependencies"]
    standalone_names = set(STANDALONE_GAMES) | {install.package_name for install in STANDALONE_GAMES.values()}

    test_dependencies = optional_dependencies["test"]
    standalone_test_dependencies = [
        dependency for dependency in test_dependencies if any(name in dependency for name in standalone_names)
    ]

    assert standalone_test_dependencies == []


def test_metta_reexports_each_standalone_game_via_cogames_extra() -> None:
    pyproject = _load_pyproject(REPO_ROOT / "pyproject.toml")
    optional_dependencies = pyproject["project"]["optional-dependencies"]
    direct_dependencies = pyproject["project"]["dependencies"]
    uv_sources = pyproject["tool"]["uv"]["sources"]
    expected_reexport_extras = {name: [f"cogames[{name}]"] for name in STANDALONE_GAMES}
    actual_reexport_extras = {
        name: dependencies
        for name, dependencies in optional_dependencies.items()
        if name not in METTA_NON_STANDALONE_EXTRAS
    }

    assert actual_reexport_extras == expected_reexport_extras
    for install in STANDALONE_GAMES.values():
        assert install.package_name not in direct_dependencies
        assert install.package_name not in uv_sources


def test_bitworld_extra_installs_external_env_package() -> None:
    cogames_pyproject = _load_pyproject(REPO_ROOT / "packages" / "cogames" / "pyproject.toml")
    cogames_dependencies = cogames_pyproject["project"]["dependencies"]
    cogames_optional_dependencies = cogames_pyproject["project"]["optional-dependencies"]
    cogames_uv_sources = cogames_pyproject["tool"]["uv"]["sources"]
    metta_pyproject = _load_pyproject(REPO_ROOT / "pyproject.toml")
    metta_optional_dependencies = metta_pyproject["project"]["optional-dependencies"]

    assert "bitworld" not in cogames_dependencies
    assert cogames_optional_dependencies["bitworld"] == ["bitworld"]
    assert cogames_uv_sources["bitworld"] == BITWORLD_SOURCE
    assert metta_optional_dependencies["bitworld"] == ["cogames[bitworld]"]
