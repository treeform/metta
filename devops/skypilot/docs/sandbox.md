# Sandboxes

Sandboxes provide persistent GPU development environments for experimentation and debugging. Unlike training jobs that
terminate after completion, sandboxes remain running until you stop them.

## Quick Start

```bash
# Launch a new sandbox
./devops/skypilot/sandbox.py
```

## Checking Sandbox Status

```bash
# Show existing sandboxes and management commands
./devops/skypilot/sandbox.py
```

## Creating a Sandbox

```bash
# Launch a new sandbox
./devops/skypilot/sandbox.py new

# Launch with multiple GPUs
./devops/skypilot/sandbox.py new --gpus 4

# Launch with specific git branch
./devops/skypilot/sandbox.py new --git-ref feature/my-branch

# Increase wait timeout for cluster initialization
./devops/skypilot/sandbox.py new --wait-timeout 600

# Connect to your sandbox
ssh <sandbox-name>
```

## Managing Sandboxes

For AI assistant sandbox operations, prefer `do.sandbox-ops`.

```bash
# Connect to a running sandbox
ssh <sandbox-name>

# Run a command in /workspace/metta
uv run sky exec <sandbox-name> -- env -C /workspace/metta git status --short --branch

# Run a host-level command
uv run sky exec <sandbox-name> -- nvidia-smi

# Inspect the SkyPilot queue for a sandbox
uv run sky queue <sandbox-name> --all-users --skip-finished

# Stop sandbox (preserves data, saves costs)
uv run sky stop <sandbox-name>

# Restart a stopped sandbox
uv run sky start <sandbox-name>

# Delete sandbox completely
uv run sky down <sandbox-name>

# Check logs if sandbox is stuck in INIT
uv run sky logs <sandbox-name>

# Retry launch for stuck clusters
uv run sky launch -c <sandbox-name> --no-setup
```

## Cost Management

- Sandboxes automatically stop after **48 hours** to prevent runaway costs
- L4 GPU instances cost approximately:
  - 1 GPU: ~$0.70-0.90/hour
  - 2 GPUs: ~$1.40-1.80/hour
  - 4 GPUs: ~$2.80-3.60/hour
  - 8 GPUs: ~$5.60-7.20/hour

To disable auto-stop:

```bash
uv run sky autostop --cancel <sandbox-name>
```

## Cursor IDE Integration

Connect to sandboxes (or any SkyPilot-managed machine) directly through Cursor:

1. Install the "Remote - SSH" extension (Ctrl+Shift+X / Cmd+Shift+X)
2. Open the "Remote Explorer" tab in the sidebar — SkyPilot machines appear under "SSH TARGETS"
3. Right-click a machine and select "Connect to Host in New Window"
4. Use "Open Folder" to navigate to your project directory

You can now edit files, run terminals, and debug directly on the remote machine.
