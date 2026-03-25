---
name: cg.gen-sprite
description: Generate pixel art sprites for mettagrid using Retro Diffusion on Replicate
args: <description> [--model rd-plus|rd-fast|rd-animation|rd-tile] [--style STYLE] [--size WxH] [--category agents|objects|resources|terrain|icons|actions] [--name filename]
---

# Generate MettagGrid Sprite

Generate pixel art sprites for mettagrid using Retro Diffusion models on Replicate.

## Prerequisites

- `REPLICATE_API_TOKEN` environment variable must be set (get one at https://replicate.com/account/api-tokens)
- Install the replicate package: `uv pip install replicate`

## Workflow

1. Parse the user's description and optional arguments.
2. Generate the sprite using `tools/gen_sprite.py`.
3. Show the generated image to the user for review.
4. If the user approves, the image is already saved in the correct asset directory.
5. Remind the user to rebuild the atlas if needed: `cd packages/mettagrid/nim/mettascope && nimble genAtlas`

## Command

```bash
uv run python tools/gen_sprite.py "<description>" [options]
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--model` | `rd-plus` | Model: `rd-plus` (quality), `rd-fast` (speed), `rd-animation`, `rd-tile` |
| `--style` | auto | Style preset (auto-selected based on category if omitted) |
| `--size` | auto | Image dimensions `WxH` (auto-selected based on category if omitted) |
| `--category` | `objects` | Asset category: `agents`, `objects`, `resources`, `terrain`, `icons`, `actions` |
| `--name` | auto | Output filename (without extension) |
| `--no-remove-bg` | | Keep background (default removes it) |
| `--tile-x` | | Enable seamless X tiling |
| `--tile-y` | | Enable seamless Y tiling |
| `--palette` | | Path to palette image for color consistency |
| `--num` | `1` | Number of variants to generate |
| `--seed` | random | Seed for reproducibility |
| `--output-dir` | auto | Override output directory |

### Category Defaults

| Category | Default Size | Default Style | Notes |
|----------|-------------|---------------|-------|
| `agents` | 192x192 | `character_turnaround` | Directional sprites for game agents |
| `objects` | 128x128 | `game_asset` (rd-fast) / `default` (rd-plus) | Buildings, extractors, items |
| `resources` | 64x64 | `item_sheet` | Collectible resource icons |
| `terrain` | 512x512 | `topdown_map` | Terrain stamps and tiles |
| `icons` | 64x64 | `ui_element` (rd-plus) / `ui` (rd-fast) | UI icons |
| `actions` | 64x64 | `skill_icon` (rd-plus) / `game_asset` (rd-fast) | Action indicator sprites |

### Available Styles

**rd-plus:** `default`, `retro`, `watercolor`, `textured`, `cartoon`, `ui_element`, `item_sheet`, `character_turnaround`, `environment`, `isometric`, `isometric_asset`, `topdown_map`, `topdown_asset`, `classic`, `topdown_item`, `low_res`, `mc_item`, `mc_texture`, `skill_icon`

**rd-fast:** `default`, `simple`, `detailed`, `retro`, `game_asset`, `portrait`, `texture`, `ui`, `item_sheet`, `character_turnaround`, `1_bit`, `low_res`, `mc_item`, `mc_texture`, `no_style`

**rd-animation:** `four_angle_walking` (48x48), `walking_and_idle` (48x48), `small_sprites` (32x32), `vfx` (24-96px square)

**rd-tile:** `tileset`, `tileset_advanced`, `single_tile`, `tile_variation`, `tile_object`, `scene_object`

### Examples

```bash
# Generate a carbon extractor building
uv run python tools/gen_sprite.py "carbon extractor building, industrial, dark metal" --category objects --name carbon_extractor

# Generate a resource icon
uv run python tools/gen_sprite.py "glowing blue battery cell" --category resources --name battery_blue --size 64x64

# Generate terrain tile
uv run python tools/gen_sprite.py "dark rocky ground with crystals" --category terrain --tile-x --tile-y

# Generate agent sprite with directional views
uv run python tools/gen_sprite.py "armored scout robot" --category agents --model rd-animation --style four_angle_walking

# Generate 4 variants to pick from
uv run python tools/gen_sprite.py "ancient altar with runes" --category objects --num 4

# Use a palette from an existing sprite for color consistency
uv run python tools/gen_sprite.py "oxygen extractor" --category objects --palette packages/mettagrid/nim/mettascope/data/objects/carbon_extractor.png
```
