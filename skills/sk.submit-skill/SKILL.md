---
name: sk.submit-skill
description:
  Use when you need to commit and submit skill file changes - handles worktree, lint, commit, submit, publish, and
  merge-when-ready
---

# Submit Skill

Submit skill changes through Graphite with lint passing and a visible PR URL.

**Announce at start:** "Submitting skill changes via worktree."

## Workflow

1. Create or switch to the skill branch/worktree.
2. Run `cb.lint-fix`; do not submit while lint is failing.
3. Commit the skill/docs changes.
4. Submit and publish through Graphite; confirm the PR is visible and CI has started.
5. Enable GitHub auto-merge if appropriate.
6. Monitor CI/review comments; use `pr.fix-branch` if issues appear.
7. Report the Graphite PR URL and clean up merged worktrees with `wt.cleanup`.

## Commands

```bash
SKILL_NAME="<skill-name>"
BRANCH_NAME="$(whoami)/skill-$SKILL_NAME"
wt switch "$BRANCH_NAME" || wt switch --create "$BRANCH_NAME"
```

```bash
git add -A skills/ docs/skills.md docs/ai/skills.md
gt create "$BRANCH_NAME" -m "feat(skills): $SKILL_NAME skill

Co-Authored-By: Codex <noreply@openai.com>"
gt submit --no-interactive --merge-when-ready --publish
```

For an existing published branch, prefer a follow-up commit:

```bash
git add -A
git commit -m "docs(skills): update $SKILL_NAME guidance"
gt submit --no-interactive --merge-when-ready --publish
```

Enable auto-merge when the PR is ready:

```bash
PR_NUMBER=$(gh pr list --head "$BRANCH_NAME" --json number -q '.[0].number')
gh pr merge "$PR_NUMBER" --auto --squash
```

Graphite URL:

```text
https://app.graphite.dev/github/pr/Metta-AI/metta/<PR_NUMBER>
```

Use `gt modify` only for local unpublished cleanup or explicit history rewrites.

## Integration

- **Uses:** `cb.lint-fix`, `pr.fix-branch`, `wt.cleanup`
- **Called by:** `sk.make-skill`
