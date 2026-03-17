# Shared AI Skills

Shared AI skills and commands for use with Claude Code, Codex, and Cursor.

Prefix conventions and namespaces live in `docs/skills.md`.

## Setup

### For Claude Code + Codex

In this repo, `.claude/skills` and `.codex/skills` symlink to the sibling `cogents` checkout at `../cogents/skills`. Run
`./scripts/setup-cogents.sh` to clone or fast-forward that checkout and verify the shared checkout layout. If you want
to install those skills outside the repo, run:

```bash
./scripts/skills-sync.sh
```

### For Cursor

The rule file at `.cursor/rules/skills.mdc` tells Cursor to discover the live catalog from `.cursor/skills/` instead of
depending on a duplicate list in this repo.

## Discovering Skills

Do not maintain a second copy of the shared skill inventory in `metta`. The live catalog is the sibling `cogents`
checkout itself, exposed in-repo through `.claude/skills`, `.codex/skills`, and `.cursor/skills`.

To inspect the current shared skills:

```bash
find -L .cursor/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

Use `docs/skills.md` for namespace conventions and the live definitions under `.claude/skills/<skill-name>/SKILL.md`,
`.codex/skills/<skill-name>/SKILL.md`, or `.cursor/skills/<skill-name>/SKILL.md`.
