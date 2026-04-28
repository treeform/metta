from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from cogames.standalone_games import STANDALONE_GAMES

REPO_ROOT = Path(__file__).resolve().parents[1]
BITWORLD_SOURCE = {
    "git": "https://github.com/Metta-AI/bitworld.git",
    "rev": "7203d529a895e8eabc1eefdc3d2c4252eb2ac6ea",
}
COGAMES_NON_STANDALONE_EXTRAS = {"bitworld", "neural", "test"}
METTA_NON_STANDALONE_EXTRAS = {"bitworld", "mamba", "public-envs"}
BITWORLD_MUMMY_SOURCE = "https://github.com/guzba/mummy.git"
BITWORLD_MUMMY_REF = "31ea34f2f6f8aa880ac65bc136373dc06568fcd9"


def _load_pyproject(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _locked_bitworld_ref() -> str:
    lockfile = _load_pyproject(REPO_ROOT / "uv.lock")
    for package in lockfile["package"]:
        if package["name"] == "bitworld":
            return package["source"]["git"].rsplit("#", 1)[1]
    raise AssertionError("uv.lock is missing the bitworld package")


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


def test_episode_runner_dockerfiles_build_locked_bitworld_ref() -> None:
    bitworld_ref = _locked_bitworld_ref()
    nim_dependencies = "nimble install -y pixie jsony zippy webby crunchy"

    for path in [
        REPO_ROOT / "packages" / "cogames" / "Dockerfile.episode_runner",
        REPO_ROOT / "metta" / "setup" / "tools" / "dev" / "Dockerfile.episode_runner.local",
    ]:
        dockerfile = path.read_text(encoding="utf-8")
        assert f"ARG BITWORLD_REF={bitworld_ref}" in dockerfile
        assert f"ARG MUMMY_REF={BITWORLD_MUMMY_REF}" in dockerfile
        assert f"git clone {BITWORLD_MUMMY_SOURCE} /tmp/mummy" in dockerfile
        assert "cd /tmp/mummy && git checkout ${MUMMY_REF} && \\\n    nimble install -y && \\" in dockerfile
        assert nim_dependencies in dockerfile
        assert "cp among_them/*.png among_them/*.aseprite /opt/bitworld/among_them/" in dockerfile
        assert "mkdir -p /opt/bitworld/among_them /opt/bitworld/clients/data" in dockerfile
        assert (
            "cp clients/data/pallete.png clients/data/letters.png clients/data/numbers.png /opt/bitworld/clients/data/"
        ) in dockerfile

        if path.name == "Dockerfile.episode_runner":
            assert "COGAMES_WHEEL=$(ls /ctx/cogames-*.whl)" in dockerfile
            assert "--find-links /ctx" in dockerfile
