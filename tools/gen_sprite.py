#!/usr/bin/env python3
"""Generate pixel art sprites for mettagrid using Retro Diffusion on Replicate."""

import argparse
import os
import sys
from pathlib import Path

import replicate

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSET_DIR = REPO_ROOT / "packages" / "mettagrid" / "nim" / "mettascope" / "data"

CATEGORY_DEFAULTS = {
    "agents": {"size": (192, 192), "style_plus": "character_turnaround", "style_fast": "character_turnaround"},
    "objects": {"size": (128, 128), "style_plus": "default", "style_fast": "game_asset"},
    "resources": {"size": (64, 64), "style_plus": "item_sheet", "style_fast": "item_sheet"},
    "terrain": {"size": (512, 512), "style_plus": "topdown_map", "style_fast": "texture"},
    "icons": {"size": (64, 64), "style_plus": "ui_element", "style_fast": "ui"},
    "actions": {"size": (64, 64), "style_plus": "skill_icon", "style_fast": "game_asset"},
}

MODEL_IDS = {
    "rd-plus": "retro-diffusion/rd-plus",
    "rd-fast": "retro-diffusion/rd-fast",
    "rd-animation": "retro-diffusion/rd-animation",
    "rd-tile": "retro-diffusion/rd-tile",
}

# rd-animation styles lock dimensions; use these instead of category defaults.
ANIMATION_STYLE_SIZES = {
    "four_angle_walking": (48, 48),
    "walking_and_idle": (48, 48),
    "small_sprites": (32, 32),
    "vfx": (48, 48),  # valid range 24-96, square only
}
ANIMATION_DEFAULT_STYLE = "four_angle_walking"


def parse_size(size_str: str) -> tuple[int, int]:
    parts = size_str.lower().split("x")
    return int(parts[0]), int(parts[1])


def main():
    parser = argparse.ArgumentParser(description="Generate pixel art sprites for mettagrid")
    parser.add_argument("description", help="Text description of the sprite to generate")
    parser.add_argument("--model", default="rd-plus", choices=MODEL_IDS.keys(), help="Retro Diffusion model")
    parser.add_argument("--style", default=None, help="Style preset (auto-selected if omitted)")
    parser.add_argument("--size", default=None, help="Image dimensions WxH (auto-selected if omitted)")
    parser.add_argument("--category", default="objects", choices=CATEGORY_DEFAULTS.keys(), help="Asset category")
    parser.add_argument("--name", default=None, help="Output filename (without extension)")
    parser.add_argument("--no-remove-bg", action="store_true", help="Keep background")
    parser.add_argument("--tile-x", action="store_true", help="Seamless X tiling")
    parser.add_argument("--tile-y", action="store_true", help="Seamless Y tiling")
    parser.add_argument("--palette", default=None, help="Path to palette image")
    parser.add_argument("--num", type=int, default=1, help="Number of variants")
    parser.add_argument("--seed", type=int, default=None, help="Seed for reproducibility")
    parser.add_argument("--output-dir", default=None, help="Override output directory")
    args = parser.parse_args()

    token = os.environ.get("REPLICATE_API_TOKEN")
    if not token:
        print("Error: REPLICATE_API_TOKEN environment variable not set.", file=sys.stderr)
        print("Get a token at https://replicate.com/account/api-tokens", file=sys.stderr)
        sys.exit(1)

    cat_defaults = CATEGORY_DEFAULTS[args.category]

    if args.model == "rd-animation":
        style = args.style or ANIMATION_DEFAULT_STYLE
        if args.size:
            width, height = parse_size(args.size)
        else:
            width, height = ANIMATION_STYLE_SIZES.get(style, (48, 48))
    else:
        if args.size:
            width, height = parse_size(args.size)
        else:
            width, height = cat_defaults["size"]

        if args.style:
            style = args.style
        elif args.model == "rd-tile":
            style = "tileset"
        elif args.model == "rd-plus":
            style = cat_defaults["style_plus"]
        else:
            style = cat_defaults["style_fast"]

    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = ASSET_DIR / args.category

    output_dir.mkdir(parents=True, exist_ok=True)

    base_name = args.name or args.description.lower().replace(" ", "_")[:40]

    model_id = MODEL_IDS[args.model]
    input_params: dict = {
        "prompt": args.description,
        "style": style,
        "width": width,
        "height": height,
    }

    if args.model not in ("rd-animation", "rd-tile"):
        input_params["remove_bg"] = not args.no_remove_bg

    if args.model != "rd-animation" and args.num > 1:
        input_params["num_images"] = args.num

    if args.model == "rd-animation":
        input_params["return_spritesheet"] = True

    if args.tile_x:
        input_params["tile_x"] = True
    if args.tile_y:
        input_params["tile_y"] = True

    if args.palette:
        palette_path = Path(args.palette)
        if not palette_path.exists():
            print(f"Error: Palette image not found: {palette_path}", file=sys.stderr)
            sys.exit(1)
        palette_file = open(palette_path, "rb")
        input_params["input_palette"] = palette_file

    if args.seed is not None:
        input_params["seed"] = args.seed

    print(f"Generating with {model_id}...")
    print(f"  Prompt: {args.description}")
    print(f"  Style: {style}")
    print(f"  Size: {width}x{height}")
    print(f"  Category: {args.category}")
    print(f"  Remove BG: {not args.no_remove_bg}")

    output = replicate.run(model_id, input=input_params)

    if "input_palette" in input_params:
        input_params["input_palette"].close()

    if not isinstance(output, list):
        output = [output]

    saved_paths = []
    for i, file_output in enumerate(output):
        if args.num > 1:
            filename = f"{base_name}_{i + 1}.png"
        else:
            filename = f"{base_name}.png"

        output_path = output_dir / filename
        with open(output_path, "wb") as f:
            f.write(file_output.read())

        saved_paths.append(output_path)
        print(f"  Saved: {output_path}")

    print(f"\nGenerated {len(saved_paths)} sprite(s) in {output_dir}")
    print("\nTo rebuild the atlas:")
    print("  cd packages/mettagrid/nim/mettascope && nimble genAtlas")


if __name__ == "__main__":
    main()
