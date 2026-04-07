#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from script_paths import DATA_DIR

BASE_UNITS = 64
SPRITE_SIZE = 192
SCALE = SPRITE_SIZE // BASE_UNITS

COUNTER_TOP = (240, 236, 229, 255)
COUNTER_EDGE = (214, 206, 195, 255)
CABINET_FRONT = (100, 130, 144, 255)
CABINET_PANEL = (118, 147, 161, 255)
CABINET_SIDE = (74, 92, 104, 255)
CABINET_OUTLINE = (53, 66, 76, 255)
KICKPLATE = (44, 52, 60, 255)
HANDLE = (220, 188, 118, 255)
SHADOW = (14, 20, 26, 84)
TEXT = (68, 78, 88, 255)
WOOD = (190, 150, 98, 255)
WOOD_DARK = (132, 95, 60, 255)
STEEL = (162, 174, 184, 255)
STEEL_DARK = (96, 108, 118, 255)


@dataclass(frozen=True)
class SpriteSpec:
    filename: str
    kind: str
    accent: tuple[int, int, int]


SPECS: tuple[SpriteSpec, ...] = (
    SpriteSpec("overcooked_wall.png", "wall", (0, 0, 0)),
    SpriteSpec("overcooked_veg_station.png", "veg", (98, 190, 110)),
    SpriteSpec("overcooked_meat_station.png", "meat", (204, 110, 100)),
    SpriteSpec("overcooked_plate_station.png", "plate", (228, 233, 238)),
    SpriteSpec("overcooked_chopping_station.png", "chopping", (196, 156, 96)),
    SpriteSpec("overcooked_cooking_station.png", "cooking", (234, 146, 78)),
    SpriteSpec("overcooked_cooking_ready.png", "cooking_ready", (124, 208, 138)),
    SpriteSpec("overcooked_cooking_burned.png", "cooking_burned", (188, 82, 72)),
    SpriteSpec("overcooked_fryer_station.png", "fryer", (238, 188, 92)),
    SpriteSpec("overcooked_fryer_ready.png", "fryer_ready", (246, 214, 114)),
    SpriteSpec("overcooked_fryer_burned.png", "fryer_burned", (180, 90, 70)),
    SpriteSpec("overcooked_serving_station.png", "serving", (246, 214, 128)),
    SpriteSpec("overcooked_wash_station.png", "wash", (116, 188, 228)),
    SpriteSpec("overcooked_order_board.png", "order_board", (238, 160, 100)),
)


def _stable_seed(name: str) -> int:
    return int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:8], "big")


def _s(value: int) -> int:
    return value * SCALE


def _sb(bounds: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return tuple(_s(v) for v in bounds)


def _empty_canvas() -> Image.Image:
    return Image.new("RGBA", (SPRITE_SIZE, SPRITE_SIZE), (0, 0, 0, 0))


def _add_noise(image: Image.Image, seed_name: str) -> Image.Image:
    arr = np.array(image, dtype=np.int16)
    alpha = arr[:, :, 3] > 0
    rng = np.random.default_rng(_stable_seed(seed_name))
    noise = rng.integers(-4, 5, size=(SPRITE_SIZE, SPRITE_SIZE, 1))
    arr[:, :, :3] = np.where(alpha[:, :, None], np.clip(arr[:, :, :3] + noise, 0, 255), arr[:, :, :3])
    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def _draw_shadow(draw: ImageDraw.ImageDraw) -> None:
    draw.ellipse(_sb((16, 46, 50, 58)), fill=SHADOW)
    draw.ellipse(_sb((20, 48, 46, 56)), fill=(18, 24, 30, 92))


def _draw_counter_base(
    draw: ImageDraw.ImageDraw, accent: tuple[int, int, int], *, with_side_shelf: bool = False
) -> None:
    draw.rounded_rectangle(
        _sb((14, 18, 50, 45)), radius=_s(6), fill=CABINET_FRONT, outline=CABINET_OUTLINE, width=_s(1)
    )
    draw.rounded_rectangle(_sb((12, 12, 52, 28)), radius=_s(6), fill=COUNTER_TOP, outline=CABINET_OUTLINE, width=_s(1))
    draw.rectangle(_sb((13, 17, 51, 21)), fill=COUNTER_EDGE)
    draw.rounded_rectangle(_sb((18, 22, 46, 26)), radius=_s(2), fill=(*accent, 232))
    draw.rounded_rectangle(
        _sb((17, 28, 32, 42)), radius=_s(3), fill=CABINET_PANEL, outline=(132, 160, 172, 255), width=_s(1)
    )
    draw.rounded_rectangle(
        _sb((32, 28, 47, 42)), radius=_s(3), fill=CABINET_PANEL, outline=(132, 160, 172, 255), width=_s(1)
    )
    for x in (24, 40):
        draw.rounded_rectangle(_sb((x, 33, x + 2, 38)), radius=_s(1), fill=HANDLE)
    draw.rectangle(_sb((16, 40, 48, 43)), fill=CABINET_SIDE)
    draw.rectangle(_sb((14, 43, 50, 45)), fill=KICKPLATE)
    draw.rectangle(_sb((15, 18, 49, 19)), fill=(255, 255, 255, 78))

    if with_side_shelf:
        draw.rounded_rectangle(
            _sb((42, 21, 56, 39)), radius=_s(4), fill=CABINET_FRONT, outline=CABINET_OUTLINE, width=_s(1)
        )
        draw.rounded_rectangle(
            _sb((40, 16, 58, 25)), radius=_s(4), fill=COUNTER_TOP, outline=CABINET_OUTLINE, width=_s(1)
        )
        draw.rectangle(_sb((41, 20, 57, 22)), fill=COUNTER_EDGE)
        draw.rectangle(_sb((44, 34, 54, 37)), fill=CABINET_SIDE)


def _draw_plate(draw: ImageDraw.ImageDraw, bbox: tuple[int, int, int, int], *, fill: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = _sb(bbox)
    draw.ellipse((x0, y0, x1, y1), fill=fill, outline=CABINET_OUTLINE, width=_s(1))
    inset = _s(2)
    draw.ellipse((x0 + inset, y0 + inset, x1 - inset, y1 - inset), fill=(252, 252, 250, 230))


def _draw_veg(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(_sb((18, 17, 45, 30)), radius=_s(4), fill=WOOD, outline=CABINET_OUTLINE, width=_s(1))
    draw.line(_sb((22, 19, 22, 28)), fill=WOOD_DARK, width=_s(1))
    draw.line(_sb((31, 19, 31, 28)), fill=WOOD_DARK, width=_s(1))
    draw.line(_sb((40, 19, 40, 28)), fill=WOOD_DARK, width=_s(1))
    for cx, cy, size in ((23, 19, 7), (31, 21, 9), (39, 18, 8), (28, 16, 7)):
        radius = _s(size // 2)
        x = _s(cx)
        y = _s(cy)
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            fill=(*accent, 255),
            outline=(60, 114, 68, 255),
            width=_s(1),
        )
    draw.line(_sb((23, 15, 25, 11)), fill=(68, 124, 66, 255), width=_s(1))
    draw.line(_sb((31, 17, 33, 12)), fill=(68, 124, 66, 255), width=_s(1))
    draw.line(_sb((39, 14, 41, 10)), fill=(68, 124, 66, 255), width=_s(1))


def _draw_meat(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(_sb((18, 18, 45, 30)), radius=_s(4), fill=STEEL, outline=CABINET_OUTLINE, width=_s(1))
    draw.rounded_rectangle(
        _sb((22, 19, 40, 28)), radius=_s(4), fill=(*accent, 255), outline=(132, 66, 62, 255), width=_s(1)
    )
    draw.ellipse(_sb((28, 20, 35, 25)), fill=(246, 214, 206, 230))
    draw.line(_sb((20, 17, 43, 17)), fill=(240, 244, 248, 190), width=_s(1))


def _draw_plate_station(draw: ImageDraw.ImageDraw) -> None:
    _draw_plate(draw, (18, 13, 34, 28), fill=(238, 240, 242, 255))
    _draw_plate(draw, (29, 17, 45, 31), fill=(228, 232, 238, 255))
    draw.ellipse(_sb((36, 12, 43, 18)), fill=(246, 246, 246, 255), outline=CABINET_OUTLINE, width=_s(1))


def _draw_chopping(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(_sb((18, 17, 45, 31)), radius=_s(4), fill=WOOD, outline=CABINET_OUTLINE, width=_s(1))
    draw.rounded_rectangle(_sb((40, 21, 43, 26)), radius=_s(1), fill=WOOD_DARK)
    for x, y in ((24, 23), (27, 20), (30, 24), (33, 21)):
        draw.ellipse(_sb((x, y, x + 2, y + 2)), fill=(*accent, 255))
    draw.polygon(
        tuple(_sb((p[0], p[1], p[0], p[1]))[:2] for p in ((25, 17), (36, 23), (25, 29))),
        fill=(*accent, 245),
        outline=CABINET_OUTLINE,
    )
    draw.polygon(
        tuple(_sb((p[0], p[1], p[0], p[1]))[:2] for p in ((35, 17), (43, 20), (35, 23))),
        fill=(226, 230, 236, 255),
        outline=CABINET_OUTLINE,
    )
    draw.rectangle(_sb((42, 18, 45, 22)), fill=STEEL_DARK, outline=CABINET_OUTLINE, width=_s(1))


def _draw_pan(draw: ImageDraw.ImageDraw, fill: tuple[int, int, int, int]) -> None:
    draw.ellipse(_sb((24, 16, 39, 30)), fill=fill, outline=CABINET_OUTLINE, width=_s(1))
    draw.line(_sb((39, 21, 47, 19)), fill=STEEL, width=_s(2))
    draw.line(_sb((39, 24, 46, 26)), fill=STEEL_DARK, width=_s(1))


def _draw_cooking(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int], state: str) -> None:
    draw.rounded_rectangle(_sb((18, 17, 46, 31)), radius=_s(4), fill=STEEL_DARK, outline=CABINET_OUTLINE, width=_s(1))
    for x in (24, 39):
        draw.ellipse(_sb((x - 5, 19, x + 5, 29)), fill=(48, 54, 60, 255), outline=(124, 132, 140, 255), width=_s(1))
    _draw_pan(draw, (150, 162, 174, 255))
    if state == "ready":
        fill = (*accent, 255)
    elif state == "burned":
        fill = (74, 58, 52, 255)
    else:
        fill = (236, 168, 104, 255)
    draw.ellipse(_sb((28, 19, 35, 26)), fill=fill)
    if state == "burned":
        smoke = (114, 114, 114, 210)
        draw.line(_sb((27, 16, 24, 10)), fill=smoke, width=_s(1))
        draw.line(_sb((35, 16, 38, 10)), fill=smoke, width=_s(1))
        ring = (*accent, 255)
    elif state == "ready":
        ring = (198, 240, 204, 255)
    else:
        ring = (*accent, 255)
    draw.arc(_sb((22, 14, 40, 32)), start=205, end=335, fill=ring, width=_s(1))


def _draw_fryer(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int], state: str) -> None:
    draw.rounded_rectangle(_sb((18, 17, 45, 31)), radius=_s(4), fill=STEEL, outline=CABINET_OUTLINE, width=_s(1))
    draw.rounded_rectangle(
        _sb((22, 18, 40, 28)), radius=_s(3), fill=(56, 62, 70, 255), outline=(170, 176, 182, 255), width=_s(1)
    )
    if state == "ready":
        fry_fill = (*accent, 255)
    elif state == "burned":
        fry_fill = (112, 78, 50, 255)
    else:
        fry_fill = (228, 188, 94, 255)
    for x in (25, 29, 33, 37):
        draw.line(_sb((x, 15, x - 1, 24)), fill=fry_fill, width=_s(2))
    if state == "burned":
        draw.arc(_sb((20, 13, 42, 31)), start=200, end=340, fill=(*accent, 255), width=_s(1))


def _draw_serving(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(
        _sb((18, 18, 45, 31)), radius=_s(4), fill=(224, 188, 118, 255), outline=CABINET_OUTLINE, width=_s(1)
    )
    _draw_plate(draw, (24, 16, 39, 28), fill=(246, 244, 240, 255))
    draw.ellipse(_sb((29, 13, 34, 18)), fill=(*accent, 255), outline=CABINET_OUTLINE, width=_s(1))
    draw.arc(_sb((24, 12, 39, 22)), start=185, end=355, fill=(252, 236, 184, 255), width=_s(1))
    draw.line(_sb((19, 34, 44, 34)), fill=(*accent, 225), width=_s(1))


def _draw_wash(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(_sb((18, 17, 45, 31)), radius=_s(4), fill=STEEL, outline=CABINET_OUTLINE, width=_s(1))
    draw.rounded_rectangle(
        _sb((22, 19, 41, 29)), radius=_s(4), fill=(90, 132, 150, 255), outline=(206, 224, 234, 255), width=_s(1)
    )
    draw.arc(_sb((26, 11, 40, 25)), start=205, end=350, fill=(190, 198, 208, 255), width=_s(1))
    draw.line(_sb((39, 16, 45, 13)), fill=(216, 224, 232, 255), width=_s(1))
    draw.line(_sb((44, 14, 44, 20)), fill=(216, 224, 232, 255), width=_s(1))
    for x, y in ((28, 20), (32, 22), (35, 19)):
        draw.ellipse(_sb((x, y, x + 3, y + 3)), fill=(*accent, 210))


def _draw_order_board(draw: ImageDraw.ImageDraw, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(
        _sb((18, 9, 46, 43)), radius=_s(5), fill=(88, 98, 110, 255), outline=CABINET_OUTLINE, width=_s(1)
    )
    draw.rounded_rectangle(
        _sb((22, 13, 42, 39)), radius=_s(4), fill=(238, 228, 198, 255), outline=(176, 154, 114, 255), width=_s(1)
    )
    for y in (17, 24, 31):
        draw.line(_sb((26, y, 38, y)), fill=TEXT, width=_s(1))
    draw.line(_sb((26, 37, 34, 37)), fill=(*accent, 255), width=_s(1))
    draw.line(_sb((26, 45, 26, 52)), fill=(98, 78, 60, 255), width=_s(2))
    draw.line(_sb((38, 45, 38, 52)), fill=(98, 78, 60, 255), width=_s(2))
    draw.rounded_rectangle(
        _sb((24, 6, 40, 12)), radius=_s(2), fill=(238, 160, 108, 255), outline=CABINET_OUTLINE, width=_s(1)
    )


def _draw_wall(draw: ImageDraw.ImageDraw) -> None:
    draw.rounded_rectangle(
        _sb((11, 15, 53, 47)), radius=_s(6), fill=CABINET_FRONT, outline=CABINET_OUTLINE, width=_s(1)
    )
    draw.rounded_rectangle(_sb((9, 9, 55, 25)), radius=_s(6), fill=COUNTER_TOP, outline=CABINET_OUTLINE, width=_s(1))
    draw.rectangle(_sb((10, 15, 54, 18)), fill=COUNTER_EDGE)
    for x in (18, 30, 42):
        draw.line(_sb((x, 20, x, 46)), fill=(126, 154, 168, 255), width=_s(1))
    for y in (27, 36):
        draw.line(_sb((15, y, 49, y)), fill=(124, 152, 166, 220), width=_s(1))
    draw.rounded_rectangle(
        _sb((18, 6, 46, 12)), radius=_s(2), fill=(204, 178, 132, 255), outline=CABINET_OUTLINE, width=_s(1)
    )
    for x in (22, 32, 42):
        draw.line(_sb((x, 11, x, 16)), fill=STEEL_DARK, width=_s(1))


def build_sprite(spec: SpriteSpec) -> Image.Image:
    image = _empty_canvas()
    draw = ImageDraw.Draw(image)
    _draw_shadow(draw)

    if spec.kind == "wall":
        _draw_wall(draw)
        return _add_noise(image, spec.filename)

    with_side_shelf = spec.kind in {"plate", "wash", "serving"}
    _draw_counter_base(draw, spec.accent, with_side_shelf=with_side_shelf)

    if spec.kind == "veg":
        _draw_veg(draw, spec.accent)
    elif spec.kind == "meat":
        _draw_meat(draw, spec.accent)
    elif spec.kind == "plate":
        _draw_plate_station(draw)
    elif spec.kind == "chopping":
        _draw_chopping(draw, spec.accent)
    elif spec.kind == "cooking":
        _draw_cooking(draw, spec.accent, "base")
    elif spec.kind == "cooking_ready":
        _draw_cooking(draw, spec.accent, "ready")
    elif spec.kind == "cooking_burned":
        _draw_cooking(draw, spec.accent, "burned")
    elif spec.kind == "fryer":
        _draw_fryer(draw, spec.accent, "base")
    elif spec.kind == "fryer_ready":
        _draw_fryer(draw, spec.accent, "ready")
    elif spec.kind == "fryer_burned":
        _draw_fryer(draw, spec.accent, "burned")
    elif spec.kind == "serving":
        _draw_serving(draw, spec.accent)
    elif spec.kind == "wash":
        _draw_wash(draw, spec.accent)
    elif spec.kind == "order_board":
        _draw_order_board(draw, spec.accent)
    else:
        raise ValueError(f"Unknown sprite kind: {spec.kind}")

    return _add_noise(image, spec.filename)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build deterministic Overcogged object sprites.")
    parser.add_argument("--data-dir", default=DATA_DIR.as_posix())
    parser.add_argument("--objects-dir", default="overcogged/objects")
    args = parser.parse_args()

    objects_dir = Path(args.data_dir) / args.objects_dir
    objects_dir.mkdir(parents=True, exist_ok=True)

    for spec in SPECS:
        image = build_sprite(spec)
        target = objects_dir / spec.filename
        image.save(target)
        print(f"Wrote {target}")


if __name__ == "__main__":
    main()
