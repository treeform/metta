---
name: sk.learn-skills
description:
  Use when you want to import skills from another path into your Claude Code and Cursor setup. Takes a path argument
  pointing to a directory containing skills.
---

# Learn Skills

Discover skills at a path and make selected skills available locally.

**Announce at start:** "Scanning `<path>` for skills to learn."

## Workflow

1. Find `SKILL.md` files and standalone markdown files with `name:` / `description:` frontmatter.
2. Present the found skills and ask which to import.
3. If the source is inside a git repo, symlink it into the local skill directory.
4. If the source is external or not stable across machines, recreate it with `sk.make-skill`.
5. Report imported skills, method, and locations.

## Discover

```bash
TARGET_PATH="$1"
find "$TARGET_PATH" -name "SKILL.md" -type f
grep -rl "^---" "$TARGET_PATH" --include="*.md" | head -50
```

For each candidate, read frontmatter for name and description.

## Import

```bash
SKILL_REAL_PATH=$(realpath "$SKILL_PATH")
SKILL_GIT_ROOT=$(git -C "$(dirname "$SKILL_REAL_PATH")" rev-parse --show-toplevel 2>/dev/null || echo "")
```

Symlink in-repo skills:

```bash
SKILL_NAME="<name>"
SKILL_SOURCE="<path-to-skill-dir-or-file>"
CLAUDE_SKILLS="$HOME/.claude/skills"
mkdir -p "$CLAUDE_SKILLS"
rm -f "$CLAUDE_SKILLS/$SKILL_NAME"
ln -s "$SKILL_SOURCE" "$CLAUDE_SKILLS/$SKILL_NAME"
```

For Cursor, add a concise entry to `<skill repo>/.cursor/rules/learned_skills.mdc` with name, description, and source
path.

## Integration

- **Uses:** `sk.make-skill` for external copies
- **Pairs with:** `scripts/skills-sync.sh`, `sk.sync-skills`
