# wt

CLI for managing isolated git worktree sessions. Each worktree runs in a chosen isolation mode.

The default isolation mode uses [nono](https://nono.sh/) which uses macOS Seatbelt sandbox the coding agent.

## Modes

- **nono** (default) — runs [nono](https://nono.sh/) sandbox with Claude
- **raw** — bare worktree, no isolation
- **devcontainer** — launches a devcontainer

## Quick start

```bash
# Create a worktree (default: nono mode)
wt create my-feature

# Create with a specific mode
wt create my-feature -m raw
wt create my-feature -m devcontainer

# List worktrees
wt ls

# Reattach to an existing worktree
wt attach my-feature

# Tear down
wt destroy my-feature
```

## How it works

Worktrees are created under `.worktrees/` in the repo root on a `wt/<name>` branch. Each worktree stores its mode in a
`.wtprofile.json` file so that `attach` and `destroy` know how to handle it.

## Similar tools

Imbue's [mngr](https://github.com/imbue-ai/mngr) is very similar. Like `mngr`, `wt` is sandbox-agnostic - current default is `nono` but it can change in the future.

Softmax's own [Cogent](http://github.com/metta-ai/cogent) is another approach but it's aimed at cloud, and `wt` is currently focused on local development.
