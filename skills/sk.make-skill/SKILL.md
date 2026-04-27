---
name: sk.make-skill
description:
  Use when creating a new skill or improving an existing one. Handles file setup, reviews quality, finds related skills,
  and suggests improvements.
args: <skill-name> "<description>"
---

# Make Skill

Create or materially improve a skill without duplicating an existing workflow.

**Announce at start:** "Creating new skill `<skill-name>`. I'll scan existing skills for related patterns first."

## Workflow

1. Determine the trigger, namespace, and exact end state from the user's request.
2. Read `docs/skills.md` for prefix conventions.
3. Search `skills/` for related names, triggers, and integration points.
4. Write the smallest complete `SKILL.md` that an agent can execute.
5. Review it against the quality checklist below, then fix the issues immediately.
6. Run `./scripts/skills-sync.sh` if the exposed skill catalog needs refreshing.
7. Submit with `sk.submit-skill` when the user asked for a submitted skill change.

## Skill Standard

Use this structure unless the existing skill has a simpler local pattern:

```markdown
---
name: <skill-name>
description: Use when <triggering conditions and symptoms>
---

# <Title>

<1-2 sentences with the core purpose.>

**Announce at start:** "<short status line>"

## Workflow

1. <concrete step>
2. <concrete verification>

## Integration

**Uses:** ... **Pairs with:** ...
```

Guidelines:

- Description names the trigger, not a workflow summary.
- Prefer numbered steps over flowcharts unless there is a real loop or branch.
- Include concrete commands or file paths when they are stable.
- Use concise, concrete guidance with examples; align wording with repository conventions.
- For existing skills, read the current `SKILL.md`, preserve the local structure unless it is broken, and update the
  Integration section when dependencies change.
- Keep most skills under 500 words; move bulky examples or runbooks elsewhere.
- Compose with existing skills instead of restating their procedures.
- Avoid skeletons, generic advice, and "review later" placeholders.

## Review Checklist

- Is there an existing skill that should be updated instead?
- Is the trigger specific enough to select this skill?
- Can an agent execute the workflow without guessing?
- Did the skill avoid copying long docs that already exist?
- Are verification and integration explicit?
- Did changed skill docs get formatting or sync checks when applicable?

## Integration

- **Uses:** `sk.submit-skill` when submitting changes
- **Pairs with:** `sk.sync-skills`, `cf.really`
