from pathlib import Path
from typing import Annotated

import typer

from cogames.coworld.episode_runner import EpisodeArtifacts, run_coworld_episode
from cogames.coworld.types import CoworldEpisodeJobSpec
from metta.setup.utils import info


def run_coworld_episode_cmd(
    spec_path: Annotated[Path, typer.Argument(help="Path to a CoworldEpisodeJobSpec JSON file")],
    output_dir: Annotated[
        Path, typer.Option("--output-dir", "-o", help="Directory for Coworld episode artifacts")
    ] = Path("./coworld-episode-results"),
    timeout_seconds: Annotated[float, typer.Option("--timeout-seconds", min=1.0)] = 3600.0,
    verify_replay: Annotated[bool, typer.Option("--verify-replay/--no-verify-replay")] = False,
) -> None:
    spec = CoworldEpisodeJobSpec.model_validate_json(spec_path.read_text(encoding="utf-8"))
    artifacts = EpisodeArtifacts.create(output_dir.resolve(), prefix="coworld-dev-")
    run_coworld_episode(spec, artifacts, timeout_seconds=timeout_seconds, verify_replay=verify_replay)
    info(f"Artifacts written to {artifacts.workspace}")
    info(f"Results written to {artifacts.results_path}")
