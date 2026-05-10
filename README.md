# Metta

<p align="center">
  <a href="https://github.com/Metta-AI/metta/actions/workflows/checks.yml">
    <img src="https://github.com/Metta-AI/metta/actions/workflows/checks.yml/badge.svg" alt="Tests">
  </a>
  <a href="https://discord.gg/secret-hologenesis">
    <img src="https://img.shields.io/discord/1309708848730345493?logo=discord&logoColor=white&label=Discord" alt="Discord">
  </a>
</p>

Softmax monorepo: multi-agent reinforcement learning research, game environments, tournament infrastructure, and
supporting services.

- **Website**: <https://softmax.com>
- **Discord**: <https://discord.gg/secret-hologenesis>
- **Internal links**: <https://home.softmax-research.net> (W&B, Observatory, SkyPilot, etc.)
- **Codebase overview**: [docs/overview.md](docs/overview.md)

## Installation

```bash
git clone https://github.com/Metta-AI/metta.git
cd metta
./install.sh  # Interactive setup - installs uv and system packages, configures metta
              # Run with --help to see all options
```

After installation:

```bash
metta status       # Check component status
metta install      # Install additional components
metta configure    # Reconfigure for a different profile
```

## Repository Structure

```
metta/              # Core RL training framework (private)
agent/              # Policy architecture & neural network components
packages/
  mettagrid/        # C++/Python grid environment (public, Bazel + pybind11)
  cogames/          # Game configs, missions, CLI (public)
  pufferlib-core/   # RL framework core (public)
  cortex/           # Neural memory cells (public)
cogames-agents/     # Scripted and evolved agent policies
app_backend/        # Observatory API server (FastAPI + PostgreSQL)
common/             # Shared utilities, tool framework
recipes/
  prod/             # Production recipes (CI-validated)
  experiment/       # Work-in-progress recipes
tools/              # Training/evaluation CLI (run.py)
devops/             # SkyPilot, Terraform, Helm, Docker
web/                # Observatory, softmax.com, gridworks frontends
```

Key package READMEs:
[packages/mettagrid](packages/mettagrid/README.md) |
[packages/cogames](packages/cogames/README.md) |
[cogames-agents](cogames-agents/README.md)

Package dependency rules are enforced by `import-linter` (config in `.importlinter`). Run `uv run lint-imports` to
check. See [docs/folder-hierarchy.md](docs/folder-hierarchy.md) for the internal layer diagram.

## Quick Start

### Development

```bash
metta lint
metta pytest
metta pytest --changed    # Run only tests affected by your changes
```

### Training

```bash
# Train a policy
./tools/run.py train arena run=my_experiment trainer.total_timesteps=100000

# Evaluate
./tools/run.py evaluate arena policy_uris=file://./train_dir/my_run/checkpoints

# Interactive play (opens browser)
./tools/run.py play arena

# List available tools in a recipe
./tools/run.py arena --list
```

For full tool documentation see [docs/tools.md](docs/tools.md). For training workflows (SkyPilot sandboxes, teachers,
routed adapters) see [docs/training.md](docs/training.md).
