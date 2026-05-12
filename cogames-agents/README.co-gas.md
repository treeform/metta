# co_gas

This is a historical project note for the co_gas effort. For current package
orientation, policy names, and framework docs, start with `README.md` and
`docs/README.md`.

**Mission: Get to the top of the Beta-CogsGuard leaderboard.**

We build competitive CogsGuard agents - scripted baselines, trained policies, and optimized submissions - all aimed at
ranking #1.

## Approach

1. **Scripted agent baselines** - hand-coded strategies in `cogames-agents/` covering guard and intruder roles
2. **Behavioral cloning (BC)** - train neural policies from scripted agent demonstrations
3. **PPO optimization** - fine-tune trained policies with reinforcement learning
4. **Leaderboard submission** - evaluate and submit top-performing agents

## Quick Start

```bash
# Play a scripted agent locally
uv run cogames play -m arena -p role

# Train a policy via BC or PPO
uv run cogames tutorial train -m arena

# Run a scrimmage between agents
uv run cogames scrimmage -m arena -p role
```

## Repository Structure

- `cogames-agents/` - scripted agents, evolution system, and training workflows
- `docs/` - detailed documentation (see index below)

## Docs Index

See [`docs/`](docs/) for full documentation:

- [Creating Scripted Agents](docs/creating-scripted-agents.md)
- [Evolution System Architecture](docs/evolution-system-architecture.md)
- [Training & Submission Guide](docs/training-and-submission-guide.md)
- [Scripted Agent Registry](docs/scripted-agent-registry.md)
- [Nim vs Python Agents Comparison](docs/nim-vs-python-agents-comparison.md)
- [Mettaboxes](docs/mettaboxes.md)
- [W&B Analysis](docs/wandb-analysis-cogsguard-training.md)

## Team

Rig: `co_gas/polecats/rust`
