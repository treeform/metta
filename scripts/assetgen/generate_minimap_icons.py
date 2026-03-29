#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image
from script_paths import DATA_DIR


def render_minimap_icon(source: Path, target: Path, size: int) -> None:
    with Image.open(source) as image:
        icon = image.convert("RGBA")
    if icon.size != (size, size):
        icon = icon.resize((size, size), Image.LANCZOS)
    target.parent.mkdir(parents=True, exist_ok=True)
    icon.save(target)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate minimap icons from object sprites.")
    parser.add_argument("--data-dir", default=DATA_DIR.as_posix())
    parser.add_argument("--pattern", default="overcooked_*.png")
    parser.add_argument("--size", type=int, default=33)
    parser.add_argument("--objects-dir", default="overcooked/objects")
    parser.add_argument("--minimap-dir", default="overcooked/minimap")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    objects_dir = data_dir / args.objects_dir
    minimap_dir = data_dir / args.minimap_dir

    generated = 0
    for source in sorted(objects_dir.glob(args.pattern)):
        target = minimap_dir / source.name
        render_minimap_icon(source, target, args.size)
        generated += 1

    print(f"Generated {generated} minimap icon(s) from {objects_dir / args.pattern}")


if __name__ == "__main__":
    main()
