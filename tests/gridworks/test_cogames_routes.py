import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from metta.gridworks.routes import cogames as cogames_routes


def _route_endpoint(router, path: str):  # type: ignore[no-untyped-def]
    return next(route.endpoint for route in router.routes if route.path == path)


def test_cogames_routes_do_not_import_cogsguard_directly() -> None:
    source = Path(cogames_routes.__file__).read_text()
    tree = ast.parse(source)

    imported_modules = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    imported_modules.update(
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
    )

    assert all(not module.startswith("cogsguard") for module in imported_modules)
    assert "split_variants" not in source


def test_variants_route_reads_from_requested_game_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    class AlignerRewardsVariant:
        name = "aligner"

    class DummyRegistry:
        def all(self) -> list[object]:
            return ["variant-a", AlignerRewardsVariant()]

    dummy_game = SimpleNamespace(variant_registry=DummyRegistry())
    monkeypatch.setattr(cogames_routes, "get_game", lambda name: dummy_game)

    router = cogames_routes.make_cogames_routes(game_name="dummy_game")
    endpoint = _route_endpoint(router, "/cogames/variants")

    assert endpoint() == ["variant-a"]


def test_get_mission_resolves_variants_through_cogames_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    mission = SimpleNamespace(
        with_variants=lambda variants: (captured.setdefault("variants", variants), mission)[1],
    )

    def _find_mission(game, mission_name):  # type: ignore[no-untyped-def]
        captured["mission_name"] = mission_name
        return mission

    monkeypatch.setattr(cogames_routes, "get_game", lambda name: captured.setdefault("game_name", name))
    monkeypatch.setattr(cogames_routes, "find_mission", _find_mission)
    monkeypatch.setattr(
        cogames_routes,
        "resolve_mission_variants",
        lambda game, mission, variant_names: [SimpleNamespace(name=name) for name in variant_names],
    )

    result = cogames_routes._get_mission("arena", "forest,night", game_name="dummy_game")

    assert result == mission
    assert captured["variants"] == [SimpleNamespace(name="forest"), SimpleNamespace(name="night")]
    assert captured["game_name"] == "dummy_game"
    assert captured["mission_name"] == "arena"


def test_get_mission_still_rejects_reward_variants(monkeypatch: pytest.MonkeyPatch) -> None:
    class AlignerRewardsVariant:
        name = "aligner"

    mission = SimpleNamespace(with_variants=lambda variants: mission)

    monkeypatch.setattr(cogames_routes, "get_game", lambda name: object())
    monkeypatch.setattr(cogames_routes, "find_mission", lambda game, mission_name: mission)
    monkeypatch.setattr(
        cogames_routes,
        "resolve_mission_variants",
        lambda game, mission, variant_names: [AlignerRewardsVariant()],
    )

    with pytest.raises(HTTPException) as exc_info:
        cogames_routes._get_mission("arena", "aligner")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Reward variants are not supported in this context: aligner"
