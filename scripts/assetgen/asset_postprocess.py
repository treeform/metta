#!/usr/bin/env python3
from __future__ import annotations

from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image


def _dominant_border_colors(arr: np.ndarray, max_colors: int = 4) -> list[tuple[int, int, int]]:
    h, w, _ = arr.shape
    border_pixels: list[tuple[int, int, int]] = []

    def push(x: int, y: int) -> None:
        r, g, b, a = arr[y, x]
        if a == 0:
            return
        border_pixels.append((int(r) // 8 * 8, int(g) // 8 * 8, int(b) // 8 * 8))

    for x in range(w):
        push(x, 0)
        push(x, h - 1)
    for y in range(h):
        push(0, y)
        push(w - 1, y)

    if not border_pixels:
        corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        return [tuple(int(v) for v in arr[y, x][:3]) for x, y in corners]

    return [c for c, _ in Counter(border_pixels).most_common(max_colors)]


def _near_color(rgb: np.ndarray, ref: tuple[int, int, int], tol: int) -> np.ndarray:
    ref_arr = np.array(ref, dtype=np.int16)
    diff = np.abs(rgb.astype(np.int16) - ref_arr)
    return np.all(diff <= tol, axis=2)


def flood_fill_bg(img: Image.Image, tol: int = 18) -> Image.Image:
    if img.mode != "RGBA":
        img = img.convert("RGBA")

    arr = np.array(img)
    h, w, _ = arr.shape
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]

    bg_colors = _dominant_border_colors(arr)
    candidate = alpha == 0
    for color in bg_colors:
        candidate |= _near_color(rgb, color, tol)

    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()

    def enqueue(x: int, y: int) -> None:
        if 0 <= x < w and 0 <= y < h and candidate[y, x] and not visited[y, x]:
            visited[y, x] = True
            q.append((x, y))

    for x in range(w):
        enqueue(x, 0)
        enqueue(x, h - 1)
    for y in range(h):
        enqueue(0, y)
        enqueue(w - 1, y)

    while q:
        x, y = q.popleft()
        enqueue(x - 1, y)
        enqueue(x + 1, y)
        enqueue(x, y - 1)
        enqueue(x, y + 1)

    arr[:, :, 3][visited] = 0
    return Image.fromarray(arr, "RGBA")


def alpha_bbox(alpha: np.ndarray, min_alpha: int = 1) -> tuple[int, int, int, int] | None:
    ys, xs = np.where(alpha >= min_alpha)
    if xs.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)


def crop_to_content(
    img: Image.Image,
    target_size: int,
    padding_frac: float = 0.1,
) -> Image.Image:
    alpha = np.array(img.getchannel("A"))
    bbox = alpha_bbox(alpha)
    if bbox is None:
        return img

    w, h = img.size
    minx, miny, maxx, maxy = bbox
    box_w = maxx - minx
    box_h = maxy - miny
    side = max(box_w, box_h)
    if padding_frac > 0:
        side += int(round(side * padding_frac)) * 2

    cx = minx + box_w // 2
    cy = miny + box_h // 2
    half = side // 2

    left = max(0, cx - half)
    top = max(0, cy - half)
    right = min(w, left + side)
    bottom = min(h, top + side)
    if right - left < side:
        left = max(0, right - side)
    if bottom - top < side:
        top = max(0, bottom - side)

    cropped = img.crop((left, top, right, bottom))
    if target_size and cropped.size != (target_size, target_size):
        cropped = cropped.resize((target_size, target_size), Image.LANCZOS)
    return cropped


def purple_bg_mask(arr: np.ndarray) -> np.ndarray:
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    a = arr[:, :, 3]
    # Use a wide purple range so we can key both bright-magenta and muted
    # violet backgrounds produced by different image models.
    return (a > 0) & (r >= 50) & (b >= 85) & (g <= 175) & (np.abs(r - b) <= 130)


def flood_fill_purple_bg(img: Image.Image) -> Image.Image:
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    arr = np.array(img)
    mask = purple_bg_mask(arr)
    if not mask.any():
        return img

    h, w = mask.shape
    visited = np.zeros(mask.shape, dtype=bool)
    q: deque[tuple[int, int]] = deque()

    def enqueue(x: int, y: int) -> None:
        if 0 <= x < w and 0 <= y < h and mask[y, x] and not visited[y, x]:
            visited[y, x] = True
            q.append((x, y))

    for x in range(w):
        enqueue(x, 0)
        enqueue(x, h - 1)
    for y in range(h):
        enqueue(0, y)
        enqueue(w - 1, y)

    while q:
        x, y = q.popleft()
        enqueue(x - 1, y)
        enqueue(x + 1, y)
        enqueue(x, y - 1)
        enqueue(x, y + 1)

    arr[:, :, 3][visited] = 0
    return Image.fromarray(arr, "RGBA")


def apply_postprocess(
    img: Image.Image,
    target_size: int,
    tol: int = 18,
    purple_to_white: bool = False,
    purple_bg: bool = False,
) -> Image.Image:
    if img.mode != "RGBA":
        img = img.convert("RGBA")

    if purple_bg:
        img = flood_fill_purple_bg(img)
    else:
        img = flood_fill_bg(img, tol)

    img = crop_to_content(img, target_size)

    if purple_to_white:
        arr = np.array(img)
        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]
        a = arr[:, :, 3]
        mask = (a > 0) & (r >= 180) & (b >= 180) & (g <= 120)
        arr[:, :, 0][mask] = 255
        arr[:, :, 1][mask] = 255
        arr[:, :, 2][mask] = 255
        img = Image.fromarray(arr, "RGBA")

    return img


def tmp_path_for(target: Path, out_dir: Path, tmp_dir: Path) -> Path:
    try:
        relative = target.relative_to(out_dir)
    except ValueError:
        return tmp_dir / target.name
    return tmp_dir / relative


def postprocess_to_target(
    source: Path,
    target: Path,
    size: int,
    tol: int,
    purple_to_white: bool,
    purple_bg: bool,
) -> None:
    with Image.open(source) as existing:
        img = existing.convert("RGBA")
    img = apply_postprocess(img, size, tol, purple_to_white, purple_bg)
    target.parent.mkdir(parents=True, exist_ok=True)
    img.save(target)
