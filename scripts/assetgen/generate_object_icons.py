#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageOps
from script_paths import DATA_DIR


def render_object_icon(source: Path, target: Path, size: int, canvas_height: int) -> None:
    with Image.open(source) as image:
        icon = image.convert("RGBA")
    icon = ImageOps.contain(icon, (size, size), method=Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (size, canvas_height), (0, 0, 0, 0))
    x = (size - icon.width) // 2
    y = max(0, (canvas_height - icon.height) // 2)
    canvas.alpha_composite(icon, (x, y))

    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target)


def canonical_object_icon_name(source: Path) -> str:
    name = source.stem.removeprefix("overcooked_")
    if name.endswith("_station"):
        name = name[: -len("_station")]
    elif name.endswith("_ready") or name.endswith("_burned"):
        name = name.rsplit("_", 1)[0]
    return f"{name}.png"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate score-panel object icons from object sprites.")
    parser.add_argument("--data-dir", default=DATA_DIR.as_posix())
    parser.add_argument("--pattern", default="overcooked_*.png")
    parser.add_argument("--size", type=int, default=64)
    parser.add_argument("--canvas-height", type=int, default=65)
    parser.add_argument("--objects-dir", default="objects")
    parser.add_argument("--icons-dir", default="icons/objects")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    objects_dir = data_dir / args.objects_dir
    icons_dir = data_dir / args.icons_dir

    generated = 0
    canonical_sources: dict[str, Path] = {}
    for source in sorted(objects_dir.glob(args.pattern), key=lambda path: (path.stem.endswith("_station"), path.stem)):
        canonical_sources[canonical_object_icon_name(source)] = source
    for target_name, source in sorted(canonical_sources.items()):
        target = icons_dir / target_name
        render_object_icon(source, target, args.size, args.canvas_height)
        generated += 1

    print(f"Generated {generated} icon(s) from {objects_dir / args.pattern}")


if __name__ == "__main__":
    main()
