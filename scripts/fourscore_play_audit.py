from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from mettagrid.runner.rollout import run_episode_local
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri
from recipes.experiment import cogsguard_four_score

DEFAULT_OUT_DIR = Path("train_dir/fourscore_play_audit")


def _summary_from_stats(stats: dict[str, object]) -> dict[str, float]:
    agent_stats = stats.get("agent", [])
    if not isinstance(agent_stats, list):
        agent_stats = []
    game_stats = stats.get("game", {})
    if not isinstance(game_stats, dict):
        game_stats = {}
    totals: dict[str, float] = {}
    for agent in agent_stats:
        if not isinstance(agent, dict):
            continue
        for key, value in agent.items():
            totals[key] = totals.get(key, 0.0) + float(value)
    keys = [
        "miner.gained",
        "aligner.gained",
        "scrambler.gained",
        "scout.gained",
        "heart.gained",
        "heart.lost",
        "agent/miner.amount",
        "agent/aligner.amount",
        "agent/scrambler.amount",
        "agent/scout.amount",
        "agent/junction.aligned_by_agent",
        "agent/junction.scrambled_by_agent",
        "agent/action.bump_resource_extractor.success",
        "agent/action.bump_gear_station.success",
        "agent/action.bump_supply_depot.success",
        "agent/inventory.carbon.gained",
        "agent/inventory.oxygen.gained",
        "agent/inventory.germanium.gained",
        "agent/inventory.silicon.gained",
        "aligned_junction_held",
    ]
    summary = {key: totals.get(key, 0.0) for key in keys}
    game_keys = [
        key
        for key in game_stats
        if any(
            token in key
            for token in (
                ".deposited",
                ".withdrawn",
                ".aligned",
                ".scrambled",
                "junction",
                "tokens_written",
                "tokens_dropped",
                "tokens_free_space",
            )
        )
    ]
    for key in sorted(game_keys):
        value = game_stats.get(key, 0.0)
        summary[key] = float(value) if isinstance(value, int | float) else 0.0
    return summary


def main(
    episodes: int = typer.Option(3, help="Number of episodes to run."),
    seed: int = typer.Option(42, help="Base seed."),
    max_steps: int = typer.Option(3000, help="Episode max steps."),
    cogs_per_team: int = typer.Option(8, help="Agents per team."),
    num_teams: int = typer.Option(4, help="Number of teams."),
    policy_uri: str = typer.Option(
        "metta://policy/role?miner=16&aligner=8&scrambler=8",
        help="Policy URI for all agents.",
    ),
    out_dir: Annotated[Path, typer.Option(help="Directory for saved results.")] = DEFAULT_OUT_DIR,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    env = cogsguard_four_score.make_env(cogs_per_team=cogs_per_team, num_teams=num_teams, max_steps=max_steps)
    policy_spec = policy_spec_from_uri(policy_uri, device="cpu")
    console = Console()
    aggregate: list[dict[str, object]] = []

    for episode_idx in range(episodes):
        episode_seed = seed + episode_idx
        episode_dir = out_dir / f"seed_{episode_seed}"
        episode_dir.mkdir(parents=True, exist_ok=True)
        results, _ = run_episode_local(
            policy_specs=[policy_spec],
            assignments=[0] * env.game.num_agents,
            env=env,
            replay_path=episode_dir / "replay.json.z",
            seed=episode_seed,
            max_action_time_ms=10000,
            device="cpu",
            render_mode="none",
            autostart=True,
        )
        results_path = episode_dir / "results.json"
        results_path.write_text(results.model_dump_json(indent=2))
        summary = _summary_from_stats(results.stats)
        record = {
            "seed": episode_seed,
            "steps": results.steps,
            "reward_sum": float(sum(results.rewards)),
            "summary": summary,
            "results_path": str(results_path.resolve()),
            "replay_path": str((episode_dir / "replay.json.z").resolve()),
        }
        aggregate.append(record)
        console.print(json.dumps(record, indent=2, sort_keys=True))

    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(aggregate, indent=2, sort_keys=True))
    console.print(f"Saved audit logs to {summary_path}")


if __name__ == "__main__":
    typer.run(main)
