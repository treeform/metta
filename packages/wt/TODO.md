# TODO

Initializers on `wt create`:
- Run `uv sync` and `pnpm i` on creation (optionally?)
- Make `metta.NAME.local.code-workspace` file

`wt destroy` fails because of root-owned bazel files. Run `metta clean` or chown first.

Mark non-standard worktree locations in `wt ls` (like `.claude/worktrees`), handle them correctly.

Find a way to auto-code `wt` itself - two-level sandboxing?

Transform `wt create --yolo` -> `claude --dangerously-skip-permissions`

Consider switching from worktrees to fresh git clones.

Activate the correct virtualenv for the worktree: devenv? during attach?

Add cmux scripting. But make sure `/tmp/cmux.socket` is not accessible from the sandbox.

Copy over `.claude/settings.local.json`.

Per-sandbox $TMPDIR.

`wt ls` should look up orphan worktrees under `.worktrees/`, even if they're not mentioned in `git worktree list`.

# Done

Rename to `softmaxwt` (done, was `softmax.wt`).

Some tests.

Refactor isolation mode-specific code into `wt.isolation`.

`wt create` flag to pick what to run - Claude, shell, codex, etc.

Figure out what `wt attach` should do - Claude or shell? Or more commands?
- option for nono
- option for claude vs shell
