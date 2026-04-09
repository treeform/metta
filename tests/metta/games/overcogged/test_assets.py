from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

from metta.games.games import make_game

REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_ROOT = REPO_ROOT / "packages" / "mettagrid" / "nim" / "mettascope" / "data"

OBJECT_ASSETS = {
    "objects/overcooked_veg_station.png": (192, 192),
    "objects/overcooked_meat_station.png": (192, 192),
    "objects/overcooked_plate_station.png": (192, 192),
    "objects/overcooked_chopping_station.png": (192, 192),
    "objects/overcooked_cooking_station.png": (192, 192),
    "objects/overcooked_cooking_ready.png": (192, 192),
    "objects/overcooked_cooking_burned.png": (192, 192),
    "objects/overcooked_fryer_station.png": (192, 192),
    "objects/overcooked_fryer_ready.png": (192, 192),
    "objects/overcooked_fryer_burned.png": (192, 192),
    "objects/overcooked_serving_station.png": (192, 192),
    "objects/overcooked_wash_station.png": (192, 192),
    "objects/overcooked_order_board.png": (192, 192),
}

RESOURCE_ASSETS = {
    "resources/veg.png": (64, 64),
    "resources/meat.png": (64, 64),
    "resources/chopped_veg.png": (64, 64),
    "resources/chopped_meat.png": (64, 64),
    "resources/chop_veg_progress.png": (64, 64),
    "resources/chop_meat_progress.png": (64, 64),
    "resources/clean_plate.png": (64, 64),
    "resources/dirty_plate.png": (64, 64),
    "resources/dish_salad.png": (64, 64),
    "resources/dish_soup.png": (64, 64),
    "resources/dish_fries.png": (64, 64),
    "resources/queue_salad.png": (64, 64),
    "resources/queue_soup.png": (64, 64),
    "resources/queue_fries.png": (64, 64),
    "resources/ticket_salad.png": (64, 64),
    "resources/ticket_soup.png": (64, 64),
    "resources/ticket_fries.png": (64, 64),
    "resources/pot_soup_cooking.png": (64, 64),
    "resources/pot_soup_ready.png": (64, 64),
    "resources/pot_soup_burned.png": (64, 64),
    "resources/pot_timer.png": (64, 64),
    "resources/pot_ready_age.png": (64, 64),
    "resources/fryer_fries_cooking.png": (64, 64),
    "resources/fryer_fries_ready.png": (64, 64),
    "resources/fryer_fries_burned.png": (64, 64),
    "resources/fryer_timer.png": (64, 64),
    "resources/fryer_ready_age.png": (64, 64),
    "resources/wash_progress.png": (64, 64),
}

ICON_OBJECT_ASSETS = {
    "icons/objects/veg.png",
    "icons/objects/meat.png",
    "icons/objects/plate.png",
    "icons/objects/chopping.png",
    "icons/objects/cooking.png",
    "icons/objects/fryer.png",
    "icons/objects/serving.png",
    "icons/objects/wash.png",
    "icons/objects/order_board.png",
}

MINIMAP_ASSETS = {
    "minimap/overcooked_veg_station.png",
    "minimap/overcooked_meat_station.png",
    "minimap/overcooked_plate_station.png",
    "minimap/overcooked_chopping_station.png",
    "minimap/overcooked_cooking_station.png",
    "minimap/overcooked_cooking_ready.png",
    "minimap/overcooked_cooking_burned.png",
    "minimap/overcooked_fryer_station.png",
    "minimap/overcooked_fryer_ready.png",
    "minimap/overcooked_fryer_burned.png",
    "minimap/overcooked_serving_station.png",
    "minimap/overcooked_wash_station.png",
    "minimap/overcooked_order_board.png",
}
ASSET_SIZE_GROUPS: dict[str, tuple[str, ...]] = {
    "objects": tuple(OBJECT_ASSETS.keys()),
    "resources": tuple(RESOURCE_ASSETS.keys()),
    "icons_objects": tuple(ICON_OBJECT_ASSETS),
    "minimap": tuple(MINIMAP_ASSETS),
}
SIZE_BUDGET_MULTIPLIERS: dict[str, float] = {
    "objects": 4.0,
    "resources": 4.0,
    "icons_objects": 4.0,
    "minimap": 4.0,
}
BASELINE_GROUP_DIRS: dict[str, str] = {
    "objects": "objects",
    "resources": "resources",
    "icons_objects": "icons/objects",
    "minimap": "minimap",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atlas_entries(path: Path) -> set[str]:
    if path.suffix == ".png":
        raw = path.read_bytes()
        assert raw.startswith(b"\x89PNG\r\n\x1a\n"), f"{path} is not a PNG atlas"
        offset = 8
        while offset < len(raw):
            chunk_len = int.from_bytes(raw[offset : offset + 4], "big")
            offset += 4
            chunk_type = raw[offset : offset + 4]
            offset += 4
            chunk_data = raw[offset : offset + chunk_len]
            offset += chunk_len + 4
            if chunk_type == b"siAT":
                data = json.loads(chunk_data.decode("utf-8"))
                break
        else:
            raise AssertionError(f"missing siAT atlas metadata in {path}")
    else:
        data = json.loads(path.read_text())
    return set(data["entries"].keys())


def _sprite_key(relative_path: str) -> str:
    assert relative_path.endswith(".png")
    return relative_path[:-4]


def _p95(values: list[int]) -> int:
    ordered = sorted(values)
    idx = int(0.95 * (len(ordered) - 1))
    return ordered[idx]


def test_overcooked_assets_exist_with_expected_dimensions() -> None:
    for relative, expected_size in {**OBJECT_ASSETS, **RESOURCE_ASSETS}.items():
        path = DATA_ROOT / relative
        assert path.exists(), f"missing asset: {relative}"
        with Image.open(path) as image:
            assert image.size == expected_size, f"{relative} size mismatch: got={image.size} expected={expected_size}"

    for relative in MINIMAP_ASSETS:
        path = DATA_ROOT / relative
        assert path.exists(), f"missing minimap asset: {relative}"
        with Image.open(path) as image:
            assert image.size == (33, 33), f"{relative} size mismatch: got={image.size} expected=(33, 33)"

    for relative in ICON_OBJECT_ASSETS:
        path = DATA_ROOT / relative
        assert path.exists(), f"missing icon asset: {relative}"
        with Image.open(path) as image:
            assert image.size == (64, 65), f"{relative} size mismatch: got={image.size} expected=(64, 65)"


def test_overcooked_assets_do_not_reuse_unknown_placeholders() -> None:
    unknown_object_hash = _sha256(DATA_ROOT / "objects/unknown.png")
    unknown_resource_hash = _sha256(DATA_ROOT / "resources/unknown.png")
    unknown_minimap_hash = _sha256(DATA_ROOT / "minimap/unknown.png")
    undefined_icon_hash = _sha256(DATA_ROOT / "icons/undefined.png")

    for relative in OBJECT_ASSETS:
        assert _sha256(DATA_ROOT / relative) != unknown_object_hash, f"{relative} matches objects/unknown.png"
    for relative in RESOURCE_ASSETS:
        assert _sha256(DATA_ROOT / relative) != unknown_resource_hash, f"{relative} matches resources/unknown.png"
    for relative in MINIMAP_ASSETS:
        assert _sha256(DATA_ROOT / relative) != unknown_minimap_hash, f"{relative} matches minimap/unknown.png"
    for relative in ICON_OBJECT_ASSETS:
        assert _sha256(DATA_ROOT / relative) != undefined_icon_hash, f"{relative} matches icons/undefined.png"


def test_overcooked_ticket_icons_are_distinct_from_queue_icons() -> None:
    for recipe in ("salad", "soup", "fries"):
        queue_hash = _sha256(DATA_ROOT / f"resources/queue_{recipe}.png")
        ticket_hash = _sha256(DATA_ROOT / f"resources/ticket_{recipe}.png")
        assert ticket_hash != queue_hash, f"ticket_{recipe}.png should be distinct from queue_{recipe}.png"


def test_overcooked_atlas_entries_include_canonical_assets() -> None:
    silky_entries = _atlas_entries(DATA_ROOT / "silky.atlas.png")
    for relative in OBJECT_ASSETS:
        assert _sprite_key(relative) in silky_entries, f"missing silky atlas entry: {relative}"
    for relative in MINIMAP_ASSETS:
        assert _sprite_key(relative) in silky_entries, f"missing silky atlas entry: {relative}"
    for relative in RESOURCE_ASSETS:
        assert _sprite_key(relative) in silky_entries, f"missing silky atlas entry: {relative}"
    for relative in ICON_OBJECT_ASSETS:
        assert _sprite_key(relative) in silky_entries, f"missing silky atlas entry: {relative}"


def test_overcooked_runtime_config_relies_on_canonical_assets() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    render = env.game.render

    assert render.assets["order_board"][0].asset == "overcooked_order_board"
    assert "wall" not in render.assets


def test_overcooked_assets_size_budget_matches_mainline_classes() -> None:
    baseline_p95_by_group: dict[str, int] = {}
    for group_name, relative_dir in BASELINE_GROUP_DIRS.items():
        baseline_dir = DATA_ROOT / relative_dir
        current_asset_names = {Path(relative).name for relative in ASSET_SIZE_GROUPS[group_name]}
        baseline_sizes = [
            path.stat().st_size for path in baseline_dir.glob("*.png") if path.name not in current_asset_names
        ]
        assert baseline_sizes, f"missing baseline assets for {group_name}"
        baseline_p95_by_group[group_name] = _p95(baseline_sizes)

    for group_name, relative_assets in ASSET_SIZE_GROUPS.items():
        multiplier = SIZE_BUDGET_MULTIPLIERS[group_name]
        budget_bytes = int(round(baseline_p95_by_group[group_name] * multiplier))
        for relative in relative_assets:
            size_bytes = (DATA_ROOT / relative).stat().st_size
            assert size_bytes <= budget_bytes, (
                f"{relative} is {size_bytes} bytes; budget is {budget_bytes} bytes for group={group_name}"
            )
