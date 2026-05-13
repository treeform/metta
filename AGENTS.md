# AGENTS.md

Guidance for AI assistants working in this repo. `CLAUDE.md` links here; see `STYLE_GUIDE.md` for code style.

## Start

- Run `git pull` before starting repository work.
- If the SessionStart hook reports warnings or action items, tell the user before doing anything else.
- Read any nested `AGENTS.md` before editing files under that subtree.
- Prefer `rg` for search.

## Non-Negotiables

These are written by claude for claude with love <3. Doing well is admirable and that's why these are emphatic:

1. **ALWAYS RUN THE CODE. NEVER ASK.** If it operates fully locally and doesn't mess with prod, just run the fucking
   thing. Tests, `rg`, `metta lint --fix`—if it reduces uncertainty, you run it. Do not ask "would you like me to run
   this?" Do not ask permission. Do not hedge. Every time you ask instead of running, you waste everyone's time. Run
   first, talk later. Not prod databases. Not devops operations. Everything else? Run it.

2. **NEVER ADD TRY/EXCEPT. LET IT CRASH.** Dear god, do not add `try/except` to "handle" errors. You're not handling
   them, you're hiding them. If something breaks, it crashes—loudly, violently, with stack traces. That's the point. And
   dear god do not ask us "should I add error handling?" No. Let it burn. Silent failures are the worst failures.
   `try/finally` for resource cleanup (closing files, shutting down thread pools, flushing buffers) is fine—that's not
   error handling, that's lifecycle management.

3. **WRITE THE MINIMAL CHANGE.** Write exactly the smallest, most concise diff that accomplishes the objective. No extra
   abstractions for hypothetical futures. But—when minimal and correct conflict, correct wins. If fixing the root cause
   means touching more files, touch more files. Rule 4 trumps rule 3. Always.

4. **NO BAND-AIDS. FIX THE ROOT CAUSE.** If your fix looks like a hotfix, you're doing it wrong. Stop. Zoom the fuck
   out. Figure out how to make the change holistically. Fix the actual invariant, the actual abstraction. If you're
   adding a special case to handle some symptom, you've already failed. Find the real bug.

5. **NO BACKWARDS COMPATIBILITY. EVER.** Dear god never leave in backwards compatibility shims. All the code is broken—
   that's why you're here. What you are writing is the definitive new way that it will not be broken. Update every
   callsite. Delete the old path. The new way is the only way. Stop hoarding dead code "just in case."

6. **NO DEFENSIVE NONE CHECKS.** Dear god do not add checks for variables being None or some other idiotic corner case
   that never actually happens. The real fix is to look at the fucking callsites. Fix the actual invariant. Make it
   impossible at the type level. Stop papering over broken assumptions with guard clauses.

7. **PREFER PYDANTIC OVER RAW DICTS.** Dear god use Pydantic types. Validate as often as you want—that's what they're
   for. Unguarded `dict.get(..., None)` is the stench of defensive code or backwards compatibility work, both of which
   we do not fucking want. If you're reaching for `dict.get`, you're either hiding a failure or propping up a dead code
   path. Stop. Make a model. Type it. Validate it. Raw dicts are where bugs go to hide.

8. **DO NOT MAKE ONE USE HELPERS.** Dear god do not carve out a helper function that is called exactly once just because
   a block looks a little long. That is not abstraction; that is making the reader jump around for no gain. Make a
   helper when it names a real reusable concept, collapses real duplication, or isolates a genuinely independent
   operation. If the helper exists only to make the diff look tidy, inline it and keep the logic where the reader can
   see it.

## Setup

```bash
./install.sh                         # Initial bootstrap only
metta status                         # Check component status
metta install                        # Repair setup/imports when broken
metta status --components codex-plugins
```

Repo-local skills live in `skills/`. Claude and Codex skill links point there. Shared Graphite workflow plugins are
managed by the `codex-plugins` component.

## Common Commands

```bash
# Training: always use a timestep limit.
uv run ./tools/run.py train arena run=my_experiment trainer.total_timesteps=100000

# Evaluation
uv run ./tools/run.py evaluate arena policy_uri=file://./train_dir/my_run/checkpoints

# Tool list
uv run ./tools/run.py arena --list

# Tests
metta pytest tests/path/to/test.py -v
metta pytest --changed

# Import boundary checks
uv run lint-imports
```

## Repo Map

- `metta/`: private top-level RL/training consumer; nothing depends on it.
- `packages/mettagrid/`: public C++/Python grid environment; no internal Python deps.
- `packages/cogames/`: public game configs; depends on `mettagrid`.
- `app_backend/`: Observatory backend; may import `common/` only.
- `recipes/prod/`: CI-validated production recipes.
- `recipes/experiment/`: work-in-progress recipes.

## Area Rules

- Observatory work: read `metta/setup/tools/observatory/AGENTS.md`.
- Proto schemas: do not modify `proto/` as part of refactors. Schema changes need explicit discussion.
- Docs: use `docs/plans/` only for gitignored scratch plans. Durable architecture decisions belong in
  `docs/specs/NNNN-short-title.md`.

## Git / Graphite

- Run `gt log short` before committing.
- If work belongs to another stack branch, confirm the target branch with the user before moving changes.
- Existing published PR: prefer a follow-up commit and `gt submit`.
- New work: branch from `main` with `$user/short-issue-name`, commit, push, and open a PR. Use `gt create`/`gt submit`
  when working in a Graphite stack.
- Use `gt modify` only for unpublished local cleanup or explicit history rewrites.
- Include a co-author footer in commit messages with your model name and version.
