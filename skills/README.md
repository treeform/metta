# Skills

This folder keeps repo-local metta skill definitions. Shared and runtime-fallback skills live in the sibling `cogents`
checkout.

Layout

- Each skill lives at `skills/<name>/SKILL.md`.
- The `SKILL.md` file keeps the same YAML front matter format used by Codex.

Installing skills locally

- Run `./scripts/setup-cogents.sh` to clone or fast-forward `../cogents`, verify the shared checkout layout, and rebuild
  the merged local skill catalog at `.local/skills-catalog`.
- To install skills outside the repo, run `./scripts/skills-sync.sh`.

Notes

- This repo does not assume a fixed Claude Code skills directory. Set `CLAUDE_SKILLS_DIR` explicitly.
- The live catalog is built with precedence:
  `metta/skills` -> `../cogents/skills` -> `../cogents/src/mind/skills`.
- Skills should live in the repo where they are actually used. Keep metta-specific operator skills here, shared markdown
  skills in `../cogents/skills`, and legacy/runtime fallback markdown skills in `../cogents/src/mind/skills` until
  they are migrated.
- If the same skill name exists in multiple roots, the earlier root shadows the later one.
- `./scripts/setup-cogents.sh` warns when same-named skills drift across roots so cleanup candidates stay visible.
- Use a `.private` file in a skill directory to exclude it from bulk sync if needed.
- Discover the live merged catalog from `.claude/skills`, `.codex/skills`, or `.cursor/skills`.
- `docs/ai/skills.md` explains setup and discovery instead of duplicating the inventory.
