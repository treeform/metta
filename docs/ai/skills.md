# Shared AI Skills

Shared AI skills and commands for use with Claude Code, Codex, and Cursor.

Prefix conventions and namespaces live in `docs/skills.md`.

## Setup

### For Claude Code + Codex

In this repo, `.claude/skills` and `.codex/skills` both point directly at repo-local `skills/`.

Graphite workflow skills that moved out of `metta` live in `Metta-AI/softmax-plugins`.

- Claude resolves them through the GitHub marketplace declared in `.claude/settings.json`.
- Codex resolves them globally from the home-local checkout managed by `metta install codex-plugins`.

Fresh checkouts should run:

```bash
./install.sh
```

That ensures the shared Codex marketplace checkout exists at `~/repos/softmax-plugins`, repairs
`~/.agents/plugins/marketplace.json`, and creates stable `~/plugins/<name>` symlinks for the shared Codex plugins.

To inspect whether the shared checkout is missing, stale, or off-branch:

```bash
metta status --components codex-plugins
```

If you previously used the old global sync path for `pr.*` or `st.*`, remove those stale `~/.codex/skills/*` symlinks.
The home-local Codex marketplace wiring is now the intended source for the migrated Graphite workflows.

If you want to sync repo-local metta skills into your global Claude/Codex skill directories, run:

```bash
./scripts/skills-sync.sh
```

If you intentionally want to sync the merged local catalog instead, build it first and pass it explicitly:

```bash
./scripts/setup-cogents.sh
./scripts/skills-sync.sh ./.local/skills-catalog
```

### For Cursor

The rule file at `.cursor/rules/skills.mdc` tells Cursor to discover the live catalog from `.cursor/skills/` instead of
depending on a duplicate list in this repo.

## Discovering Skills

Do not maintain a second copy of the live skill inventory in `metta`.

To inspect repo-local skills:

```bash
find -L .codex/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

To inspect the installed shared Graphite workflow plugin skills:

```bash
find -L ~/plugins/pr-workflow/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

Use `docs/skills.md` for namespace conventions and the live definitions under `.claude/skills/<skill-name>/SKILL.md`,
`.codex/skills/<skill-name>/SKILL.md`, or `~/plugins/pr-workflow/skills/<skill-name>/SKILL.md`.
