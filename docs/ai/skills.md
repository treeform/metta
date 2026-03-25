# Shared AI Skills

Shared AI skills and commands for use with Claude Code, Codex, and Cursor.

Prefix conventions and namespaces live in `docs/skills.md`.

## Setup

### For Claude Code + Codex

In this repo, `.claude/skills` and `.codex/skills` symlink to a generated merged catalog at `.local/skills-catalog`.
`./scripts/setup-cogents.sh` clones or fast-forwards the sibling `../cogents` checkout, verifies the shared checkout
layout, and rebuilds the merged catalog with precedence:

- `metta/skills`
- `../cogents/skills`
- `../cogents/src/mind/skills`

If the same skill name exists in multiple roots, the earlier root shadows the later one in the generated catalog.
The setup flow also warns when same-named skills differ across roots so drift is visible without breaking the local
catalog.
If you want to install that merged catalog outside the repo, run:

```bash
./scripts/skills-sync.sh
```

### For Cursor

The rule file at `.cursor/rules/skills.mdc` tells Cursor to discover the live catalog from `.cursor/skills/` instead of
depending on a duplicate list in this repo.

## Discovering Skills

Do not maintain a second copy of the live skill inventory in `metta`. The live catalog is the merged local view exposed
through `.claude/skills`, `.codex/skills`, and `.cursor/skills`, built from `metta/skills`, sibling
`../cogents/skills`, and the legacy/runtime fallback tree at `../cogents/src/mind/skills`.

To inspect the current shared skills:

```bash
find -L .cursor/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

Use `docs/skills.md` for namespace conventions and the live definitions under `.claude/skills/<skill-name>/SKILL.md`,
`.codex/skills/<skill-name>/SKILL.md`, or `.cursor/skills/<skill-name>/SKILL.md`.
