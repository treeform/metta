---
name: cb.fix-address-correct
description: 'Use when checking whether an addressed fix is correct and landing the needed follow-up.'
---

# Fix Address Correct

## Trigger

- Primary: "address whether their fix is correct"
- Variant: "new fixup branch so we dont need to patch"
- Variant: "comment on our docs branch"

## Workflow

- Reproduce the issue in a focused way (failing test, lint error, traceback, or CI failure).
- Apply the smallest code or test change that resolves the issue.
- Verify with targeted checks first, then broader checks if needed.
- Summarize root cause and the concrete fix made.
