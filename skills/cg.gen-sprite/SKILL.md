---
name: cg.gen-sprite
description: Generate pixel art sprites for mettagrid using Retro Diffusion on Replicate
args:
  <description> [--model rd-plus|rd-fast|rd-animation|rd-tile] [--style STYLE] [--size WxH] [--category
  agents|objects|resources|terrain|icons|actions] [--name filename]
---

# Generate Sprite

Generate pixel art sprites for mettagrid with `tools/gen_sprite.py`.

## Prerequisites

- `REPLICATE_API_TOKEN` is set.
- `replicate` is installed in the environment.

## Workflow

1. Parse the user's description and category.
2. Run `tools/gen_sprite.py` with explicit output name/category when the asset destination matters.
3. Show the generated image for review.
4. If the atlas consumes the asset, rebuild it: `cd packages/mettagrid/nim/mettascope && nimble genAtlas`.

## Command

```bash
uv run python tools/gen_sprite.py "<description>" [options]
```

Key options:

| Flag                   | Default   | Notes                                                           |
| ---------------------- | --------- | --------------------------------------------------------------- |
| `--model`              | `rd-plus` | `rd-plus`, `rd-fast`, `rd-animation`, `rd-tile`                 |
| `--category`           | `objects` | `agents`, `objects`, `resources`, `terrain`, `icons`, `actions` |
| `--style`              | auto      | style preset for the model                                      |
| `--size`               | auto      | `WxH`                                                           |
| `--name`               | auto      | output filename without extension                               |
| `--num`                | `1`       | variants                                                        |
| `--seed`               | random    | reproducibility                                                 |
| `--palette`            | none      | match an existing sprite palette                                |
| `--tile-x`, `--tile-y` | false     | seamless tiling                                                 |
| `--no-remove-bg`       | false     | keep background                                                 |

Common category defaults: agents `192x192`, objects `128x128`, resources/icons/actions `64x64`, terrain `512x512`.

## Examples

```bash
uv run python tools/gen_sprite.py "carbon extractor building, industrial, dark metal" --category objects --name carbon_extractor
uv run python tools/gen_sprite.py "glowing blue battery cell" --category resources --name battery_blue --size 64x64
uv run python tools/gen_sprite.py "dark rocky ground with crystals" --category terrain --tile-x --tile-y
uv run python tools/gen_sprite.py "armored scout robot" --category agents --model rd-animation --style four_angle_walking
uv run python tools/gen_sprite.py "ancient altar with runes" --category objects --num 4
uv run python tools/gen_sprite.py "oxygen extractor" --category objects --palette packages/mettagrid/nim/mettascope/data/objects/carbon_extractor.png
```
