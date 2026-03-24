---
name: game.build-player
description:
  Use when you need to design or repair a CoGames player end to end, from mined prior art through mechanics mapping,
  full-episode audit and profiling, leaderboard gap analysis, and local scrimmage gates.
---

# Build Player

## Overview

This is the meta-skill for making a strong CoGames player. It composes the focused `game.*` skills into one loop that
starts with prior-art mining and ends with a local gauntlet that is strong enough to justify upload.

**Announce at start:** "I’m running the full player-build loop: mine prior work, map mechanics, audit and profile full episodes, close the leaderboard gap, then clear the scrimmage gauntlet."

## The Process

```dot
digraph build_player {
  rankdir=TB; node [shape=box];
  logs [label="1. game.log-mine-player-design"];
  mechanics [label="2. game.map-mechanics"];
  audit [label="3. game.audit-complete-episode"];
  profile [label="4. game.profile-complete-episode"];
  gap [label="5. game.leaderboard-gap"];
  gauntlet [label="6. game.scrimmage-gauntlet"];
  submit [label="7. cg.submit (optional)"];

  logs -> mechanics -> audit -> profile -> gap -> gauntlet -> submit;
  audit -> mechanics [label="mechanics mismatch"];
  profile -> audit [label="new failure window"];
  gap -> audit [label="gap cause unclear"];
  gauntlet -> mechanics [label="regression / unstable wins"];
}
```

## Steps

1. Mine local and SSH logs first. Pull forward proved ideas, failed experiments, reused scripts, and benchmark targets.
2. Write the mechanics contract and invariants before changing the player.
3. Audit complete episodes on multiple seeds until you can point at the first concrete failure window.
4. Profile complete episodes and correlate hotspots with behavioral waste.
5. Build a leaderboard-gap table against the best baselines.
6. Run the scrimmage gauntlet until the player clears the local bar without regressions.
7. If the user wants the live tournament step, hand off to `cg.submit`.

## Quick Reference

| Phase        | Skill                           | Main output                     |
| ------------ | ------------------------------- | ------------------------------- |
| Prior art    | `game.log-mine-player-design`   | reused findings and dead ends   |
| Mechanics    | `game.map-mechanics`            | contract and invariants         |
| Audit        | `game.audit-complete-episode`   | evidence-backed failure windows |
| Profile      | `game.profile-complete-episode` | hotspots and timeout sources    |
| Gap analysis | `game.leaderboard-gap`          | ranked baseline deltas          |
| Validation   | `game.scrimmage-gauntlet`       | promotion or rejection decision |

## Integration

**Uses:** `game.log-mine-player-design`, `game.map-mechanics`, `game.audit-complete-episode`,
`game.profile-complete-episode`, `game.leaderboard-gap`, `game.scrimmage-gauntlet`  
**Pairs with:** `cg.submit`, `cg.test`, `tr.cogames-command`
