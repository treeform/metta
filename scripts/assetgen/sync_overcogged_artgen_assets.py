#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from generate_minimap_icons import render_minimap_icon
from generate_object_icons import render_object_icon
from script_paths import DATA_DIR, REPO_ROOT

ARTGEN_OUTPUT_DIR = (
    REPO_ROOT / "packages" / "mettagrid" / "nim" / "mettascope" / "tools" / "art" / "overcogged" / "artout"
)
TARGET_DATA_DIR = DATA_DIR
OBJECT_PATTERN = "overcooked_*.png"


def sync_group(source_root: Path, target_root: Path, group: str) -> int:
    copied = 0
    source_dir = source_root / group
    target_dir = target_root / group
    if not source_dir.exists():
        return copied
    target_dir.mkdir(parents=True, exist_ok=True)
    source_names = {source.name for source in source_dir.glob("*.png")}
    for target in sorted(target_dir.glob("*.png")):
        if target.name not in source_names:
            target.unlink()
    for source in sorted(source_dir.glob("*.png")):
        shutil.copy2(source, target_dir / source.name)
        copied += 1
    return copied


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Copy Overcogged ArtGen renders into canonical mettascope data dirs and regenerate derived icons."
    )
    parser.add_argument("--artout-dir", default=ARTGEN_OUTPUT_DIR.as_posix())
    parser.add_argument("--data-dir", default=TARGET_DATA_DIR.as_posix())
    return parser


def regenerate_object_derivatives(data_dir: Path) -> tuple[int, int]:
    objects_dir = data_dir / "objects"
    icons_dir = data_dir / "icons" / "objects"
    minimap_dir = data_dir / "minimap"
    icons_dir.mkdir(parents=True, exist_ok=True)
    minimap_dir.mkdir(parents=True, exist_ok=True)

    icon_count = 0
    minimap_count = 0
    object_names = {source.name for source in objects_dir.glob(OBJECT_PATTERN)}
    for target_dir in (icons_dir, minimap_dir):
        for target in sorted(target_dir.glob(OBJECT_PATTERN)):
            if target.name not in object_names:
                target.unlink()
    for source in sorted(objects_dir.glob(OBJECT_PATTERN)):
        render_object_icon(source, icons_dir / source.name, size=64, canvas_height=65)
        render_minimap_icon(source, minimap_dir / source.name, size=33)
        icon_count += 1
        minimap_count += 1
    return icon_count, minimap_count


def main() -> None:
    args = build_parser().parse_args()

    artout_dir = Path(args.artout_dir)
    data_dir = Path(args.data_dir)

    copied_groups = {group: sync_group(artout_dir, data_dir, group) for group in ("objects", "resources")}
    icon_count, minimap_count = regenerate_object_derivatives(data_dir)

    print(
        "Copied rendered assets: "
        + ", ".join(f"{group}={count}" for group, count in copied_groups.items())
        + f"; derived icons={icon_count}; derived minimap={minimap_count}"
    )


if __name__ == "__main__":
    main()
