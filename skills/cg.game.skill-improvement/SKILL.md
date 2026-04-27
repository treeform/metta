---
name: cg.game.skill-improvement
description:
  Systematically improve the game creation skills (cg.game.*) by exercising them against test games, identifying where
  they give bad guidance or miss important issues, and updating the skills with lessons learned.
---

# Game Skill Improvement

Improve the `cg.game.*` skills by testing them against real game implementations and promoting only general, repeatable
failure modes into skill text.

## Workflow

1. Pick a target game that stresses real engine capabilities.
2. Run the current game-building skill guidance against a natural user request.
3. Verify the resulting game by running tests and, when possible, playing or inspecting simulation state.
4. Classify each miss by the phase that failed: design, capability check, implementation, testing, or handoff.
5. Update the smallest relevant `cg.game.*` skill text that would have prevented the general failure.
6. Re-run enough of the target game to confirm the failure does not recur.

If the user explicitly asks for delegated evaluation, split the work into an implementer that follows the current skill
strictly and a reviewer that plays/tests the result. Otherwise do both roles locally.

## Target Selection

Rotate targets so each run exercises different mechanics:

| Game type                   | What it stresses                                          |
| --------------------------- | --------------------------------------------------------- |
| Bomberman / tower defense   | Timers, raycasts, object lifecycle, visual markers        |
| Sokoban / push puzzles      | Move-handler chains, displacement, win-state detection    |
| Tag / infection / combat    | Agent-agent interaction, team switching, role asymmetry   |
| Cooking / assembly games    | Cooperative resource chains, held items, canonical state  |
| Social or negotiation games | Whether `talk` is first-class instead of encoded as vibes |

Prefer games simple enough for one session and complex enough to expose engine assumptions.

## Failure Classification

Promote a finding only when it is general:

- Use a capability-catalog entry when the implementer picked the wrong primitive.
- Use a common mechanic pattern when the same implementation shape should recur.
- Use a stop condition when the skill should reject an impossible or misleading plan.
- Use a verification requirement when the implementation claimed behavior without running it.

Do not add game-specific trivia or warnings that merely say "be careful." Write actionable guidance, such as "use
`RaycastQuery` for directional propagation," and keep the change scoped to the phase that failed.

## Validation

Run the implementer's tests. If the environment can build mettagrid, also run the game and inspect state transitions or
`grid_objects()` for the mechanic under review. Code-only review is insufficient for gameplay correctness.

## Integration

- **Uses:** `cg.game.new-game`, `cg.game.build-player`, `cg.game.map-mechanics`, `cg.game.audit-complete-episode`
- **Outputs:** targeted updates to `cg.game.*` skills
