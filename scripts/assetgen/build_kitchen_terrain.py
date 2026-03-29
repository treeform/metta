#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from script_paths import DATA_DIR

STAMP_SIZE = 512
FLOOR_TILE = 32
MAJOR_TILE = 64
WALL_SPRITE_SIZE = 192


@dataclass(frozen=True)
class StampStyle:
    name: str
    orientation: str
    counter_color: tuple[int, int, int]
    accent_color: tuple[int, int, int]


STAMP_STYLES: tuple[StampStyle, ...] = (
    StampStyle("veg", "south", (110, 146, 160), (106, 198, 112)),
    StampStyle("meat", "south", (110, 146, 160), (204, 110, 102)),
    StampStyle("plate", "south", (120, 154, 168), (228, 234, 238)),
    StampStyle("chopping", "south", (146, 124, 96), (204, 168, 106)),
    StampStyle("cooking", "south", (106, 136, 150), (234, 146, 78)),
    StampStyle("fryer", "west", (106, 136, 150), (238, 190, 90)),
    StampStyle("serving", "west", (146, 132, 104), (246, 214, 128)),
    StampStyle("wash", "north", (106, 136, 150), (116, 188, 228)),
    StampStyle("order_board", "north", (112, 142, 156), (238, 160, 100)),
)


def _stable_seed(name: str) -> int:
    return int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:8], "big")


def _draw_floor_texture(path: Path, size: int = STAMP_SIZE) -> None:
    image = Image.new("RGBA", (size, size), (240, 236, 230, 255))
    draw = ImageDraw.Draw(image)

    for y in range(0, size, FLOOR_TILE):
        for x in range(0, size, FLOOR_TILE):
            tile_x = x // FLOOR_TILE
            tile_y = y // FLOOR_TILE
            parity = (tile_x + tile_y) % 2
            major = ((x // MAJOR_TILE) + (y // MAJOR_TILE)) % 2
            if parity == 0:
                fill = (245, 242, 236, 255)
            elif major == 0:
                fill = (236, 240, 238, 255)
            else:
                fill = (239, 234, 228, 255)
            draw.rectangle((x, y, x + FLOOR_TILE - 1, y + FLOOR_TILE - 1), fill=fill)
            draw.rectangle((x, y, x + FLOOR_TILE - 1, y + FLOOR_TILE - 1), outline=(198, 200, 198, 220), width=2)
            inset = 4
            draw.rectangle(
                (x + inset, y + inset, x + FLOOR_TILE - inset - 1, y + FLOOR_TILE - inset - 1),
                outline=(255, 255, 255, 44),
                width=1,
            )

    # Section stripes keep the floor lively without overpowering the station objects.
    for y in range(MAJOR_TILE, size, MAJOR_TILE * 2):
        draw.rectangle((0, y - 3, size - 1, y + 3), fill=(214, 190, 156, 42))
    for x in range(MAJOR_TILE, size, MAJOR_TILE * 2):
        draw.rectangle((x - 3, 0, x + 3, size - 1), fill=(168, 198, 200, 34))

    # Small seam diamonds help the map read like a finished kitchen floor.
    for y in range(MAJOR_TILE // 2, size, MAJOR_TILE):
        for x in range(MAJOR_TILE // 2, size, MAJOR_TILE):
            draw.polygon(
                ((x, y - 4), (x + 4, y), (x, y + 4), (x - 4, y)),
                fill=(220, 214, 204, 132),
            )

    # Deterministic wear speckles.
    arr = np.array(image, dtype=np.int16)
    rng = np.random.default_rng(20260306)
    ys = rng.integers(0, size, size=900)
    xs = rng.integers(0, size, size=900)
    deltas = rng.integers(-6, 7, size=900)
    for x, y, delta in zip(xs, ys, deltas, strict=True):
        arr[y, x, :3] = np.clip(arr[y, x, :3] + delta, 0, 255)

    image = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def _notch_rect(orientation: str, bounds: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = bounds
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    notch_half = 74
    depth = 88
    if orientation == "south":
        return (cx - notch_half, y1 - depth, cx + notch_half, y1 + 12)
    if orientation == "north":
        return (cx - notch_half, y0 - 12, cx + notch_half, y0 + depth)
    if orientation == "west":
        return (x0 - 12, cy - notch_half, x0 + depth, cy + notch_half)
    return (x1 - depth, cy - notch_half, x1 + 12, cy + notch_half)


def _draw_chevrons(draw: ImageDraw.ImageDraw, orientation: str, color: tuple[int, int, int, int]) -> None:
    cx = STAMP_SIZE // 2
    cy = STAMP_SIZE // 2
    offsets = (-42, -14, 14, 42)
    for off in offsets:
        if orientation == "south":
            points = [(cx - 16, cy + 120 + off), (cx, cy + 136 + off), (cx + 16, cy + 120 + off)]
        elif orientation == "north":
            points = [(cx - 16, cy - 120 - off), (cx, cy - 136 - off), (cx + 16, cy - 120 - off)]
        elif orientation == "west":
            points = [(cx - 120 - off, cy - 16), (cx - 136 - off, cy), (cx - 120 - off, cy + 16)]
        else:
            points = [(cx + 120 + off, cy - 16), (cx + 136 + off, cy), (cx + 120 + off, cy + 16)]
        draw.line(points, fill=color, width=5)


def _draw_station_marker(draw: ImageDraw.ImageDraw, style: StampStyle) -> None:
    cx = STAMP_SIZE // 2
    cy = STAMP_SIZE // 2
    accent = (*style.accent_color, 235)

    if style.name == "veg":
        draw.ellipse((cx - 32, cy - 30, cx + 32, cy + 30), fill=accent)
        draw.ellipse((cx - 8, cy - 48, cx + 8, cy - 28), fill=(72, 122, 68, 255))
    elif style.name == "meat":
        draw.rounded_rectangle((cx - 48, cy - 30, cx + 48, cy + 30), radius=12, fill=accent)
        draw.ellipse((cx + 12, cy - 6, cx + 34, cy + 14), fill=(244, 206, 196, 220))
    elif style.name == "plate":
        draw.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), fill=accent)
        draw.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(188, 196, 206, 245))
    elif style.name == "chopping":
        draw.rounded_rectangle((cx - 46, cy - 30, cx + 46, cy + 30), radius=10, fill=(172, 124, 82, 240))
        draw.rectangle((cx - 14, cy - 42, cx + 54, cy - 30), fill=(196, 202, 210, 245))
    elif style.name == "cooking":
        draw.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), outline=accent, width=8)
        draw.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), outline=(248, 188, 112, 240), width=6)
    elif style.name == "fryer":
        draw.rounded_rectangle((cx - 48, cy - 34, cx + 48, cy + 34), radius=10, fill=(98, 108, 118, 250))
        draw.rectangle((cx - 40, cy - 12, cx + 40, cy + 12), fill=accent)
    elif style.name == "serving":
        draw.rectangle((cx - 56, cy - 10, cx + 56, cy + 10), fill=accent)
        draw.rectangle((cx - 56, cy - 22, cx + 56, cy - 14), fill=(40, 40, 40, 245))
        draw.rectangle((cx - 56, cy + 14, cx + 56, cy + 22), fill=(40, 40, 40, 245))
    elif style.name == "wash":
        draw.rounded_rectangle((cx - 48, cy - 36, cx + 48, cy + 36), radius=12, fill=(98, 118, 134, 245))
        draw.rectangle((cx - 28, cy - 18, cx + 28, cy + 18), fill=accent)
    elif style.name == "order_board":
        draw.rounded_rectangle((cx - 56, cy - 42, cx + 56, cy + 42), radius=10, fill=(120, 96, 72, 245))
        draw.rectangle((cx - 42, cy - 24, cx + 42, cy + 24), fill=(238, 226, 196, 245))
        draw.line((cx - 32, cy - 6, cx + 32, cy - 6), fill=(158, 128, 96, 255), width=4)
        draw.line((cx - 32, cy + 10, cx + 32, cy + 10), fill=(158, 128, 96, 255), width=4)


def _build_station_stamp(style: StampStyle) -> Image.Image:
    image = Image.new("RGBA", (STAMP_SIZE, STAMP_SIZE), (0, 0, 0, 0))
    counter = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(counter)
    bounds = (120, 120, 392, 392)

    draw.rounded_rectangle(bounds, radius=26, fill=(*style.counter_color, 228))
    draw.rounded_rectangle(bounds, radius=26, outline=(236, 238, 236, 236), width=4)
    draw.rounded_rectangle((148, 146, 364, 176), radius=10, fill=(*style.accent_color, 200))

    notch = _notch_rect(style.orientation, bounds)
    draw.rounded_rectangle(notch, radius=14, fill=(0, 0, 0, 0))

    # Service lane / walkway cue from notch to center.
    lane_color = (72, 86, 98, 146)
    if style.orientation in {"north", "south"}:
        lane_x0 = STAMP_SIZE // 2 - 30
        lane_x1 = STAMP_SIZE // 2 + 30
        lane_y0 = 120 if style.orientation == "south" else STAMP_SIZE // 2
        lane_y1 = STAMP_SIZE // 2 if style.orientation == "south" else 392
        draw.rectangle((lane_x0, lane_y0, lane_x1, lane_y1), fill=lane_color)
    else:
        lane_y0 = STAMP_SIZE // 2 - 30
        lane_y1 = STAMP_SIZE // 2 + 30
        lane_x0 = 120 if style.orientation == "west" else STAMP_SIZE // 2
        lane_x1 = STAMP_SIZE // 2 if style.orientation == "west" else 392
        draw.rectangle((lane_x0, lane_y0, lane_x1, lane_y1), fill=lane_color)

    # Countertop seam details.
    for i in range(3):
        y = 166 + i * 66
        draw.line((142, y, 370, y), fill=(92, 108, 118, 122), width=2)

    _draw_station_marker(draw, style)

    if style.name in {"serving", "order_board"}:
        _draw_chevrons(draw, style.orientation, (*style.accent_color, 236))

    image.alpha_composite(counter)

    # Deterministic texture jitter on opaque pixels.
    arr = np.array(image, dtype=np.int16)
    alpha = arr[:, :, 3] > 0
    rng = np.random.default_rng(_stable_seed(style.name))
    noise = rng.integers(-4, 5, size=(STAMP_SIZE, STAMP_SIZE, 1))
    arr[:, :, :3] = np.where(alpha[:, :, None], np.clip(arr[:, :, :3] + noise, 0, 255), arr[:, :, :3])
    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def _draw_station_stamps(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for style in STAMP_STYLES:
        image = _build_station_stamp(style)
        image.save(out_dir / f"stamp.{style.name}.png")


def _draw_wall_sprite(path: Path) -> None:
    image = Image.new("RGBA", (WALL_SPRITE_SIZE, WALL_SPRITE_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    scale = WALL_SPRITE_SIZE // 64

    def s(value: int) -> int:
        return value * scale

    draw.ellipse((s(16), s(46), s(50), s(58)), fill=(14, 20, 26, 84))
    draw.rounded_rectangle(
        (s(11), s(15), s(53), s(47)), radius=s(6), fill=(100, 130, 144, 255), outline=(53, 66, 76, 255), width=s(1)
    )
    draw.rounded_rectangle(
        (s(9), s(9), s(55), s(25)), radius=s(6), fill=(240, 236, 229, 255), outline=(53, 66, 76, 255), width=s(1)
    )
    draw.rectangle((s(10), s(15), s(54), s(18)), fill=(214, 206, 195, 255))
    for x in (18, 30, 42):
        draw.line((s(x), s(20), s(x), s(46)), fill=(126, 154, 168, 255), width=s(1))
    for y in (27, 36):
        draw.line((s(15), s(y), s(49), s(y)), fill=(124, 152, 166, 220), width=s(1))
    draw.rounded_rectangle(
        (s(18), s(6), s(46), s(12)), radius=s(2), fill=(204, 178, 132, 255), outline=(53, 66, 76, 255), width=s(1)
    )
    for x in (22, 32, 42):
        draw.line((s(x), s(11), s(x), s(16)), fill=(96, 108, 118, 255), width=s(1))
    arr = np.array(image, dtype=np.int16)
    rng = np.random.default_rng(20260307)
    noise = rng.integers(-4, 5, size=(WALL_SPRITE_SIZE, WALL_SPRITE_SIZE, 1))
    alpha = arr[:, :, 3] > 0
    arr[:, :, :3] = np.where(alpha[:, :, None], np.clip(arr[:, :, :3] + noise, 0, 255), arr[:, :, :3])
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8), mode="RGBA").save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build deterministic overcooked kitchen terrain assets.")
    parser.add_argument("--data-dir", default=DATA_DIR.as_posix())
    parser.add_argument("--floor", default="overcooked/terrain/repeating.kitchen_floor.png")
    parser.add_argument("--stamps-dir", default="overcooked/terrain")
    parser.add_argument("--wall-object", default="overcooked/objects/overcooked_wall.png")
    parser.add_argument("--skip-floor", action="store_true")
    parser.add_argument("--skip-stamps", action="store_true")
    parser.add_argument("--skip-wall-object", action="store_true")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    floor_path = data_dir / args.floor
    stamps_dir = data_dir / args.stamps_dir
    wall_object_path = data_dir / args.wall_object

    if not args.skip_floor:
        _draw_floor_texture(floor_path)
        print(f"Wrote {floor_path}")

    if not args.skip_stamps:
        _draw_station_stamps(stamps_dir)
        print(f"Wrote station stamps in {stamps_dir}")

    if not args.skip_wall_object:
        _draw_wall_sprite(wall_object_path)
        print(f"Wrote {wall_object_path}")


if __name__ == "__main__":
    main()
