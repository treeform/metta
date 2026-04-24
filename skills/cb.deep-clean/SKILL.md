---
name: cb.deep-clean
description:
  Use when dispatching or running a meaningful behavior-preserving cleanup for one modulo bucket of metta folders, with
  a bias toward net LOC reduction, less indirection, no legacy shims, and focused verification.
args: <idx> <total> [--audit-only]
---

# Deep Clean

## Overview

Run one deep-clean pass over a deterministic modulo bucket of folders. "idx 0 of 10" means bucket `0` out of `10`
disjoint buckets. The default outcome is a small, behavior-preserving cleanup PR; use `--audit-only` only when the user
explicitly wants findings without edits.

**Announce at start:** "I’m running cb.deep-clean for bucket `<idx>` of `<total>`: I’ll scan that folder bucket, remove
real cruft, and verify the result."

## Bucket Selection

List top-level folders plus package subfolders, then choose by modulo:

```bash
IDX=<idx>
TOTAL=<total>
TARGETS=($(
  ls -d */ packages/*/ 2>/dev/null |
    sed 's#/$##' |
    grep -Ev '^(packages|proto|external|node_modules|outputs|train_dir|wandb)$' |
    sort -u |
    awk -v idx="$IDX" -v total="$TOTAL" '((NR - 1) % total) == idx'
))
printf '%s\n' "${TARGETS[@]}"
```

For launch planning, inspect all buckets with the same list:

```bash
TOTAL=<total>
ls -d */ packages/*/ 2>/dev/null |
  sed 's#/$##' |
  grep -Ev '^(packages|proto|external|node_modules|outputs|train_dir|wandb)$' |
  sort -u |
  awk -v total="$TOTAL" '{ print ((NR - 1) % total) "\t" $0 }'
```

Selection is deterministic as long as agents use the same checkout. If a selected folder is clearly generated or
irrelevant local output, skip it and say so in the final response.

## Start

1. Read `AGENTS.md` and `STYLE_GUIDE.md`.
2. Run `git pull` before work.
3. Create a branch or worktree from `origin/main`, for example `relh/deep-clean-<idx>-of-<total>`.
4. Keep edits scoped to selected bucket folders, except required callsite updates outside the bucket.
5. Do not touch `proto/`, generated outputs, `node_modules/`, `train_dir/`, `wandb/`, or production/devops operations.
   If the selected bucket includes `devops/`, only make purely local cleanup changes.

## Find Candidates

```bash
IDX=<idx>
TOTAL=<total>
TARGETS=($(
  ls -d */ packages/*/ 2>/dev/null |
    sed 's#/$##' |
    grep -Ev '^(packages|proto|external|node_modules|outputs|train_dir|wandb)$' |
    sort -u |
    awk -v idx="$IDX" -v total="$TOTAL" '((NR - 1) % total) == idx'
))
rg -n "shim|compat|backward|legacy|alias|fallback|dict\.get\(|getattr\([^,]+,[^,]+,[^)]+\)|except Exception|except:\s*$|\bis None\b|hasattr\(|callable\(" "${TARGETS[@]}" || true
rg -n -g '*.py' "^def [A-Za-z_]\w*\(|^class [A-Za-z_]\w*\(" "${TARGETS[@]}" || true
ruff check --select SIM "${TARGETS[@]}" || true
if command -v vulture >/dev/null 2>&1; then
  vulture "${TARGETS[@]}" --min-confidence 95 --exclude "*test*.py,*migrations*"
fi
```

## What To Clean

- Keep the change net-negative LOC unless a small increase unlocks larger deletion.
- Inline one-line or one-use helpers when callsites remain readable, then delete the helper.
- Delete unused aliases, shims, legacy paths, backcompat layers, and compatibility version bumps; update all in-repo
  callsites to the canonical path.
- Collapse duplicate branches, nested conditionals, wrapper classes, and disguise types into the one real abstraction.
- Replace defensive internal fallbacks (`dict.get`, `getattr(..., default)`, `x or default`) only when callsites or
  types prove the value is required. Prefer Pydantic or typed models over raw dict plumbing.
- Remove broad `try/except` and defensive `None` checks when the invariant says they cannot happen. Let real bugs crash.
- Keep generic surfaces generic. Move game/product-specific behavior from generic runners, panels, loaders, tools, or
  framework files to recipes, game modules, or domain-specific configs.
- Reduce C++ helper sprawl when a simpler container or direct flow matches the semantics.
- Preserve helpful comments that explain why. Remove comments that restate code, newline churn, and merge artifacts.
- Revert unrelated workflow, build-page, generated-file, lockfile, notebook, or CI edits outside the cleanup intent.
- Delete water-is-wet tests that only assert defaults or implementation trivia. Keep tests proving behavior, invariants,
  or real regressions.
- Canonicalize naming, routes, and entrypoints. Remove dashed/underscored aliases, duplicate command forms, and
  alternate import paths once callsites are migrated.
- Replace brittle keyword-specific parsing and ad hoc string splitting with canonical URI, config, or route parsers.
- Unify optional game/package install and play flows when several games solved the same problem differently.
- Remove import-boundary violations and misplaced dependencies by moving code to the package that owns it.
- Cull vestigial folders, transition stacks, and copied implementations once a newer package or canonical surface
  supersedes them.
- Collapse verbose override/config plumbing when existing recipes, event handlers, or typed configs express the same
  behavior.
- Keep runtime architecture in the right layer: avoid changing environment async semantics, engine behavior, or generic
  rendering panels when policy-side, recipe-side, or game-side code is the intended place.
- Prefer natural definition/list order over added priority fields or ordering scaffolds when order is already expressed
  by the data structure.

## Reject

- Style-only churn, `.keys()` rewrites, whitespace-only diffs, or moving code sideways without deleting complexity.
- New one-off abstractions, extra tests that only assert defaults, or verbose helpers that make the branch larger.
- Backwards-compatible dual paths. The cleaned path should be the only path.
- Broad edits outside the selected bucket unless required to remove the old abstraction completely.

## Validate

1. Prove every removed path is unused or unreachable with `rg`, types, tests, or direct callsite inspection.
2. Run nearest focused tests. For Python changes:

```bash
CHANGED_PY=$(git diff --name-only -- '*.py')
if [ -n "$CHANGED_PY" ]; then
  echo "$CHANGED_PY" | xargs ruff check
  echo "$CHANGED_PY" | xargs python -m py_compile
fi
```

3. Run package-local lint/test commands when available. If broad, run `metta lint --fix` and `metta pytest --changed`.
4. Check `git diff --shortstat`; if not net-negative LOC, revert low-value hunks and rescan.
5. Review the merge-base diff against `origin/main` for unintended changes and missing tests.

## Final Output

Report:

- `Bucket:` `<idx> of <total>`
- `Targets:` selected folders
- `Change:` what was removed or simplified
- `Why safe:` concrete invariant/callsite proof
- `LOC:` shortstat
- `Verification:` commands run and results
- `PR:` URL if opened, or `No PR` with the precise reason

## Integration

**Uses:** `cb.cleanup-refactor`, `cb.simplify-diff`, `cb.simplify-repo`, `cb.audit-cleanup-verify`  
**Pairs with:** `cb.review-main`, `cb.lint-fix`, `t.run-tests`, `cf.bop-it`
