## Debugging `nono` Sandbox Permissions

When a command fails due to sandbox restrictions, use these tools to diagnose and fix the issue.

### Quick diagnosis: `nono why`

Check whether a specific path or network operation is allowed or denied:

```bash
# Check if a path is readable/writable
nono why --path /some/path --op read
nono why --path /some/path --op write

# Check network access
nono why --host api.example.com --port 443

# From inside a running sandbox, query your own permissions
nono why --self --path /some/path --op write

# JSON output (useful for structured debugging)
nono why --json --path ~/.ssh --op read
```

You can also simulate a capability set without entering a sandbox:

```bash
nono why --path ./src --op write --allow .
nono why --path ~/.config --op read --profile claude-code
```

### Discover required paths: `nono learn`

Trace a command to see exactly what filesystem paths and network endpoints it accesses:

```bash
nono learn -- my-command --with-args

# Compare against an existing profile to find gaps
nono learn --profile claude-code -- my-command

# JSON output for building profiles
nono learn --json -- my-command
```

On macOS this uses `fs_usage` and requires `sudo`. On Linux it uses `strace`.

### Review past sessions: `nono audit`

Inspect what happened in a previous sandboxed run:

```bash
nono audit list --recent 5
nono audit show <session-id>
```

### Preview granted capabilities: `--dry-run`

Before running a command, preview what the sandbox will allow:

```bash
nono run --allow-cwd --read /etc --dry-run -- my-command
```

### Common gotchas

- **Sensitive paths are always blocked**: `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.kube`, `~/.docker`, and shell dotfiles
  are protected regardless of flags. Use system keystores for credentials instead of env vars.
- **Dev tool paths need explicit read access**: Version managers like `~/.cargo/bin`, `~/.local/bin`, `~/.pyenv/shims`
  need `--read` grants when spawning linters/LSPs.
- **Use `-v` / `-vv` / `-vvv`** on any nono command for progressively more detailed logging when a denial isn't obvious.
- **nono hook for Claude Code**: nono auto-installs a hook at `~/.claude/hooks/nono-hook.sh` that reports
  allowed/blocked paths on sandbox errors — check its output before trying workarounds.

## Authoring profiles

Should you need to work with nono profiles or policy, you can retrieve context using the `nono profile guide` command.
