# Skills

This folder keeps repo-local metta skill definitions. Shared cross-repo skills live in the sibling `cogents` checkout.

Layout

- Each skill lives at `skills/<name>/SKILL.md`.
- The `SKILL.md` file keeps the same YAML front matter format used by Codex.

Installing skills locally

- Run `./scripts/setup-cogents.sh` to clone or fast-forward `../cogents`, verify the shared checkout layout, and rebuild
  the merged local skill catalog at `.local/skills-catalog`.
- To install skills outside the repo, run `./scripts/skills-sync.sh`.

Notes

- This repo does not assume a fixed Claude Code skills directory. Set `CLAUDE_SKILLS_DIR` explicitly.
- Skills should live in the repo where they are actually used. Keep metta-specific skills here and shared skills in
  `../cogents/skills`.
- Use a `.private` file in a skill directory to exclude it from bulk sync if needed.
- Discover the live merged catalog from `.claude/skills`, `.codex/skills`, or `.cursor/skills`.
- `docs/ai/skills.md` explains setup and discovery instead of duplicating the inventory.
