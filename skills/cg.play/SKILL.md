---
name: cg.play
description: Run cogames play with nlanky policy and gui rendering
---

# CoGames Play

Run a game with the nlanky policy and gui rendering. Starts automatically.

## Command

```bash
uv run cogames play --mission cogsguard_machina_1.basic --policy "metta://policy/nlanky" --render=gui --autostart
```

## Customization

Override defaults via arguments:

- `--mission <name>` - Different mission
- `--policy <uri>` - Different policy URI
- `--steps <n>` - Number of steps (default: 1000)
- `--render <mode>` - gui (MettaScope), unicode, log, none
