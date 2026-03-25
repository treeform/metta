from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TRIBAL_TERRAIN_PROMPT_TARGETS = {
    "terrain/tribal.bridge.png",
    "terrain/tribal.dune.png",
    "terrain/tribal.fertile.png",
    "terrain/tribal.grass.png",
    "terrain/tribal.mud.png",
    "terrain/tribal.road.png",
    "terrain/tribal.sand.png",
    "terrain/tribal.snow.png",
    "terrain/repeating.tribal_grass.png",
    "terrain/repeating.tribal_mud.png",
}

TRIBAL_OBJECT_PROMPT_TARGETS = {
    "tribal-village/objects/altar.png",
    "tribal-village/objects/archery_range.png",
    "tribal-village/objects/barracks.png",
    "tribal-village/objects/blacksmith.png",
    "tribal-village/objects/clay_oven.png",
    "tribal-village/objects/gold.png",
    "tribal-village/objects/house.png",
    "tribal-village/objects/lumber_camp.png",
    "tribal-village/objects/magma.png",
    "tribal-village/objects/market.png",
    "tribal-village/objects/mill.png",
    "tribal-village/objects/mining_camp.png",
    "tribal-village/objects/monastery.png",
    "tribal-village/objects/river.png",
    "tribal-village/objects/stable.png",
    "tribal-village/objects/town_center.png",
    "tribal-village/objects/tree.png",
    "tribal-village/objects/university.png",
    "tribal-village/objects/weaving_loom.png",
    "tribal-village/objects/well.png",
    "tribal-village/objects/wheat_field.png",
}

TRIBAL_ASSET_WORKFLOW_FILES = [
    "tools/gen_tribal_village_assets.py",
    "metta/games/tribal_village/assets/prompts/assets.tsv",
    "metta/games/tribal_village/assets/scripts/generate_assets.py",
    "metta/games/tribal_village/assets/scripts/asset_postprocess.py",
    "metta/games/tribal_village/assets/scripts/asset_prompt_rows.py",
    "metta/games/tribal_village/assets/scripts/cliff_assets.py",
    "metta/games/tribal_village/assets/scripts/script_paths.py",
    "metta/games/tribal_village/assets/scripts/sprite_transforms.py",
]


def _load_prompt_targets(path: Path) -> set[str]:
    targets: set[str] = set()
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        assert len(parts) in (2, 3), f"expected TSV row, got: {raw!r}"
        targets.add(parts[0])
    return targets


def test_tribal_village_asset_workflow_files_exist() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    for relative_path in TRIBAL_ASSET_WORKFLOW_FILES:
        assert (repo_root / relative_path).exists(), f"missing tribal asset workflow file: {relative_path}"


def test_tribal_village_asset_prompt_manifest_covers_shipped_assets() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    prompt_targets = _load_prompt_targets(repo_root / "metta/games/tribal_village/assets/prompts/assets.tsv")
    assert TRIBAL_OBJECT_PROMPT_TARGETS.issubset(prompt_targets)
    assert TRIBAL_TERRAIN_PROMPT_TARGETS.issubset(prompt_targets)


def test_tribal_village_asset_wrapper_dry_run_uses_namespaced_targets() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        [
            sys.executable,
            "tools/gen_tribal_village_assets.py",
            "--dry-run",
            "--only",
            "tribal-village/objects/altar.png",
        ],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "tribal-village/objects/altar.png" in result.stdout
