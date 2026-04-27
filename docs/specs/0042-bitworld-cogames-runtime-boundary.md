# BitWorld Cogames Runtime Boundary

> **Status:** Draft **Author:** Codex **Created:** 2026-04-26

## Summary

BitWorld games should be installable through the existing optional `cogames[bitworld]` extra and runnable from the
`cogames` CLI without pretending they are MettaGrid mission configs. BitWorld owns the game servers, `mettagrid` owns
the low-level protocol contract used by policies and runners, and `cogames` owns discovery, launch, training,
evaluation, and tournament-facing tools.

## Problem

The current standalone-game contract assumes an optional game package imports a Python module that registers a `CoGame`
with missions and variants. BitWorld is different: each game is a Nim websocket server with `/player`, optional
`/global`, optional `/reward`, JSON config, and deterministic replay files. The `bitworld` extra already exists, but
there is no `cogames` runtime surface for discovering or running installed BitWorld games.

## Solution

Keep two explicit runtime families:

- MettaGrid CoGames: Python packages that register `CoGame` mission/variant objects and run through existing
  `play`, `run`, `train`, and `replay` flows.
- BitWorld CoGames: installed BitWorld server folders discovered from the `bitworld` package and run through
  BitWorld protocol-aware tools.

The first user-facing surface is `cogames bitworld`, which lists installed BitWorld games and delegates local play to
BitWorld's `quick_run` launcher. Later training and tournament tools should connect through `/player` and `/reward`
instead of importing game internals.

## Goals

- [x] `cogames` can discover installed BitWorld game server folders.
- [x] `cogames` can launch a BitWorld game through BitWorld's own quick-run tool.
- [x] `mettagrid` provides typed helpers for `/player` frames, controller masks, endpoint URLs, and `/reward` packets.
- [ ] BitWorld training tools consume `/player` frames and `/reward` packets through a typed boundary owned by
  `mettagrid`.
- [ ] BitWorld replay/viewer tools consume `.bitreplay` and `/global` without depending on game internals.
- [ ] Optional installs remain optional; base `metta` and `cogames` installs do not pull BitWorld.

## Non-Goals

- Rewriting BitWorld games as MettaGrid missions.
- Adding BitWorld games to the `CoGame` registry unless they expose actual Python mission configs.
- Moving BitWorld protocol definitions into `metta`.
- Shelling game logic through `cogames`; only tools and adapters belong here.

## Design

`cogames bitworld games` discovers installed games by scanning the `bitworld` package root for folders containing a
matching `<folder>/<folder>.nim` server entrypoint. Tool and protocol folders such as `client`, `common`, `docs`,
`tools`, `overworld`, and `pufferlib` are excluded.

`cogames bitworld quick-run <game>` compiles `tools/quick_run.nim` in the installed BitWorld package and then executes
the resulting launcher with the selected game, port, player count, bind address, and replay path. This keeps the build
and local client choreography in BitWorld while giving users one `cogames` entrypoint.

Future train/eval work should introduce a small typed Python protocol layer for:

- packed 128x128 `/player` frames and two-byte controller packets,
- `/reward` text packets keyed by player identity,
- optional `/global` viewer connections,
- `.bitreplay` launch/load/save paths.

That layer should be tool-facing. Games remain ordinary BitWorld servers.

The initial protocol layer lives in `mettagrid.bitworld`. It defines the current server-compatible controller mask,
input packet helpers, packed frame helpers, reward packet models, endpoint URL builders, and action-mask enumeration
that training tools can consume without depending on BitWorld's Nim internals. The existing
`mettagrid.runner.bitworld_runner` consumes these helpers for endpoint URLs, reward packets, frame unpacking, and
controller packet sends.

### Current Button Mask

The running BitWorld source in `common/protocol.nim` maps controls as:

| Control | Mask |
| --- | ---: |
| Up | `0x01` |
| Down | `0x02` |
| Left | `0x04` |
| Right | `0x08` |
| Select | `0x10` |
| A | `0x20` |
| B | `0x40` |

Client input is sent as a two-byte packet: packet kind `0x00`, followed by the button mask. The Metta stack follows the
running BitWorld source and current `docs/bitscreen_protocol.md` so launched games and trained policies use the same
masks and packet shape.

## Open Questions

1. Should the stable command eventually be `cogames play --game bitworld --mission <name>`, or should BitWorld keep a
   dedicated namespace because its runtime model is not mission/config based?
2. Which BitWorld games should be considered tournament-ready once installed: all discovered servers, or an explicit
   manifest maintained by BitWorld?
