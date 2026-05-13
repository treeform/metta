# Among Them Coworld Agent Runbook

Internal notes for agents and operators exercising the public Among Them Coworld flow from Codex, Claude, or other
sandboxed coding environments.

Keep sandbox-specific troubleshooting here, not in `web/softmax.com/public/play_amongthem.md`. Public users should see
the product prerequisites and commands, not Codex escalation language.

## Scope

Use this runbook when the public guide fails before the Coworld product path is actually running. These are environment
failures, not product bugs:

- network access is unavailable for package installs, auth, Coworld downloads, or uploads
- Docker is installed but the daemon or socket is not reachable from the agent environment
- `uv` cannot write to its default cache directory

If these preflights pass and a Coworld command still fails, capture the exact command, stderr, image tag, manifest path,
and league id before treating it as a product bug.

## Preflight

Run this from the player project used with the public guide:

```bash
uv --version
uv run coworld --help
docker info
```

`uv run coworld --help` verifies the project environment can load the Coworld CLI. `docker info` verifies the local
Docker daemon and socket before image build, local episode, or upload work.

## Network Unavailable

Common symptoms:

- `uv add cogames` or `uv run ...` cannot reach PyPI
- `softmax login`, `coworld download`, `coworld upload-policy`, or `coworld submit` cannot reach Softmax services
- errors mention DNS failure, connection timeout, `Network is unreachable`, or sandbox network denial

Operator action:

1. Confirm the agent session was launched with network access.
2. Rerun the same command from a network-enabled shell if the sandbox cannot be changed in place.
3. Use the token auth path from the public guide when only browser auth is unavailable.

Do not patch Coworld, cogames, or the public guide for a network-denied sandbox run.

## Docker Socket Unavailable

Common symptoms:

- `docker info` fails
- Docker reports `Cannot connect to the Docker daemon`
- Docker reports permission denied on `/var/run/docker.sock`
- local episode runs fail before the Coworld runner can start the game image

Operator action:

1. Start Docker Desktop or the host Docker daemon.
2. Run from an environment with access to the host Docker socket.
3. Recheck `docker info` before rerunning the public guide commands.

Do not debug Coworld runner behavior until `docker info` succeeds in the same shell.

## UV Cache Directory Unwritable

Common symptoms:

- `uv` reports permission denied under `~/.cache/uv`
- `uv` reports a read-only filesystem for its cache
- cache lock or directory creation errors happen before project code imports

Use a writable cache outside the repo:

```bash
export UV_CACHE_DIR="${TMPDIR:-/tmp}/uv-cache-$USER"
mkdir -p "$UV_CACHE_DIR"
```

Then rerun the original `uv` command unchanged. Do not commit cache directories or work around this in product code.
