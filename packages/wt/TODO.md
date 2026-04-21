Make `metta.NAME.local.code-workspace` file on `wt create`.

Refactor mode-specific code into `wt.mode` module.

Fail gracefully when `.wtprofile.json` is missing.

Mark non-standard worktree locations in `wt ls` (like `.claude/worktrees`), handle them correctly.

Figure out what `wt attach` should do - Claude or shell? Or more commands?
- option for nono
- option for claude vs shell

Fix cleanups - bazel build artifacts can't be removed without `chmod` or `sudo`.

Find a way to auto-code `wt` itself - two-level sandboxing?

`wt create` flag to pick what to run - Claude, shell, codex, etc.

Transform `wt create --yolo` -> `claude --dangerously-skip-permissions`

Consider switching from worktrees to fresh git clones.

Activate the correct virtualenv for the worktree: devenv? during attach?

Initialize the worktree with `uv sync` and `pnpm i` on creation (optionally?)

Add cmux scripting. But make sure `/tmp/cmux.socket` is not accessible from the sandbox.

Copy over `.claude/settings.local.json`.

Per-sandbox $TMPDIR.

`wt destroy` fails because of root-owned bazel files. Run `metta clean` or chown first.

`wt ls` should look up orphan worktrees under `.worktrees/`, even if they're not mentioned in `git worktree list`.

# Done

Rename to `softmaxwt` (done, was `softmax.wt`).

Some tests.
