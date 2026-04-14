---
name: cb.fix-sim-git-commit-recipes
description: 'Use when fixing sim git commit recipes.'
---

# Fix Sim Git Commit Recipes

## Trigger

- Primary: "sim git commit m recipes"
- Variant: "sim origin branch fix sim author metadata"
- Variant: "sim workspace metta git fix sim"

## Workflow

- Reproduce the issue in a focused way (failing test, lint error, traceback, or CI failure).
- Apply the smallest code or test change that resolves the issue.
- Verify with targeted checks first, then broader checks if needed.
- Summarize root cause and the concrete fix made.
