# Skills

This folder keeps repo-local metta skill definitions.

Layout

- Each skill lives at `skills/<name>/SKILL.md`.
- The `SKILL.md` file keeps the same YAML front matter format used by Codex.

Codex wiring

- `.claude/skills` and `.codex/skills` both point directly at this folder.
- `.cursor/skills` points at the generated merged catalog from `metta/skills` and sibling `cogents/skills`.
- Repo-local skills should assume plain git + GitHub PR workflows by default. Only route into Graphite when the user
  explicitly asks for Graphite or the task is clearly stack-specific.
- Graphite workflow skills are not copied into this repo-local catalog anymore. The migrated `pr.*` and `st.*` skills
  come from the global `softmax-plugins` checkout managed by `metta install codex-plugins` and are exposed through the
  home-local Codex marketplace under `~/plugins/`.

Update flow

- Fresh checkouts should run `./install.sh`, which installs the `codex-plugins` setup component for Softmax profiles.
- To inspect whether the global checkout is missing or stale, run `metta status --components codex-plugins`.
- If you previously synced `pr.*` or `st.*` into `~/.codex/skills`, remove those old global symlinks so the repo-local
  marketplace wiring is the only source for the migrated Graphite workflows.
- To prune stale global flat symlinks, run `./scripts/prune-global-skills.sh --apply`.
- To inspect the plugin-provided Graphite skills, run:

```bash
find -L ~/plugins/pr-workflow/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

Notes

- Keep metta-specific skills in `skills/`.
- Keep generic PR-shipping guidance git-first unless the skill is explicitly about Graphite or stacked branches.
- Keep shared Graphite workflow skills in `Metta-AI/softmax-plugins`.
- Use a `.private` file in a skill directory to exclude it from bulk sync if needed.
- `docs/ai/skills.md` explains setup and discovery instead of duplicating the inventory.
