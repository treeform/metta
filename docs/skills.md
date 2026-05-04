# Skill Namespaces

This repo uses dot-separated namespaces for skill names (e.g., `pr.fix-ci`).

## Prefix map

| Prefix         | Domain / Intent                                                 | Examples                                         |
| -------------- | --------------------------------------------------------------- | ------------------------------------------------ |
| `pr.`          | PR/Graphite/GitHub workflow                                     | pr.fix-ci, pr.summary                            |
| `st.`          | Stack management (Graphite stacks)                              | st.make-stack, st.split                          |
| `tr.`          | Training / run orchestration                                    | tr.cogames-command                               |
| `db.`          | Debugging / triage                                              | db.fix-traceback                                 |
| `do.`          | DevOps / infra / ops                                            | do.kiosk-update, do.sandbox-ops                  |
| `cb.`          | Codebase analysis/refactor/cleanup                              | cb.review-main, cb.cleanup-refactor              |
| `cg.`          | CoGames play / submit / dashboard                               | cg.play, cg.submit                               |
| `cg.game.`     | CoGames game creation, overhaul, and player-design workflows    | cg.game.new-game, cg.game.build-player           |
| `sk.`          | Skill management (create/update/submit/sync skills)             | sk.make-skill, sk.submit-skill                   |
| `t.`           | Testing                                                         | t.run-tests                                      |
| `wt.`          | Git worktree utilities                                          | wt.cleanup                                       |
| `r.`           | Repo scaffolding / package creation                             | r.make-package                                   |
| `cf.`          | Control-flow / meta-execution                                   | cf.really                                        |
| `hr.`          | Hiring / recruiting pipeline                                    | hr.screen-resumes                                |
| `n.`           | Nishad-specific variants (only when truly personal)             | n.debug-jobs                                     |
| `rl.research.` | RL research pipeline (full flow + phase skills)                 | rl.research.begin, rl.research.task-characterize |
| `rl.feature.`  | RL feature build pipeline (spec → algorithm → launch)           | rl.feature.begin                                 |
| `rl.improve.`  | RL recipe improvement (diagnose → fix → launch → evaluate loop) | rl.improve.begin                                 |
| `rl.analyze.`  | RL training run analysis (signal planning + analysis)           | rl.analyze.begin, rl.analyze.analyze             |
| `rl.bug_fix.`  | RL bug investigation pipeline (symptom → mechanism → fix plan)  | rl.bug_fix.begin                                 |

## Rules

Top-level `cg.game.` entrypoints:

- `cg.game.new-game` for defining a new mettagrid game's rules contract, engine fit, and variant plan
- `cg.game.build-game` for turning a known contract into a playable package, assets, tests, and variant tree
- `cg.game.build-player` for policy work on a stable game through audit, profiling, gap analysis, and scrimmages
- `cg.game.upgrade-game` for migrating an existing game contract and thin host integrations to a new compat surface
- `cg.game.upgrade-player` for migrating existing players or policies to a new compat surface without keeping old shims

- Prefer the shared prefixes above; only use `n.` for clearly personal skills.
- If a skill touches multiple domains, pick the most central intent.
- If no prefix fits, propose a new prefix in this file before adding the skill.

## Catalog discovery

Do not duplicate the live skill inventory in this file.

Repo-local metta skills live in `skills/` and are exposed through `.claude/skills/` and `.codex/skills/`.
The generated `.cursor/skills/` catalog merges `skills/` with sibling `../cogents/skills/`. The legacy
`../cogents/src/mind/skills/` tree is a cogents runtime fallback, not a user-facing metta skill source.
Shared plugin-provided skill bundles for Codex are installed globally through the `codex-plugins` setup component and
exposed under `~/plugins/*/skills/`.

The `pr.` and `st.` Graphite workflows are sourced from the home-local `softmax-plugins` checkout managed by
`metta install codex-plugins`; they are not repo-local markdown copies under `skills/`.

To inspect repo-local skills:

```bash
find -L .codex/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

To inspect the installed Graphite workflow plugin skills:

```bash
find -L ~/plugins/pr-workflow/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort
```

To remove stale flat global skill symlinks after plugin migration:

```bash
./scripts/prune-global-skills.sh --apply
```
