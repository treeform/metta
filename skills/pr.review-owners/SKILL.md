---
name: pr.review-owners
description:
  'Review the current branch using .agentowners/ directories. Finds all .agentowners/ relevant to changed files, reads
  their REVIEW.md instructions, and reviews the scoped diff for each. Use before pushing to catch issues that CI agent
  review would flag.'
---

# Review Owners

## Workflow

1. Compute the merge base: `base=$(git merge-base HEAD origin/main)`
2. List changed files: `git diff --name-only $base`
3. For each changed file, walk up the directory tree collecting every `.agentowners/` directory found along the way.
   Deduplicate the results.
4. If no `.agentowners/` directories match, report that and stop.
5. For each unique `.agentowners/` directory:
   a. Read its `REVIEW.md` for review instructions.
   b. Determine the scope — the parent directory of `.agentowners/`. If it's at the repo root, scope is all changes.
      Otherwise scope the diff to files under that parent: `git diff $base -- <parent-dir>`.
   c. Review the scoped diff following the instructions in `REVIEW.md`.
   d. Report findings with file paths and line references, grouped under a heading for that `.agentowners/` directory.
6. After all reviews, print a summary of how many `.agentowners/` directories were checked and total findings.
