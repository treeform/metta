#!/usr/bin/env -S uv run
"""Launch an interactive psql shell connected to a database via its Kubernetes secret."""

import json
import os
import time
from typing import Annotated

import typer

TARGETS = {
    # legacy
    "softmax-com": {
        "namespace": "softmax-com",
        "secret": "softmax-com-frontend-secrets",
        "db_url_env": "DATABASE_URL",
    },
    "observatory": {
        "namespace": "observatory",
        "secret": "observatory-backend-env",
        "db_url_env": "STATS_DB_URI",
    },
}

IMAGE = "postgres:17-alpine"

app = typer.Typer(add_completion=False)


@app.command()
def main(
    target: Annotated[str, typer.Argument(help=f"Database target: {', '.join(TARGETS)}")],
):
    """Connect to a production PostgreSQL database via a one-time Kubernetes pod."""
    if target not in TARGETS:
        typer.echo(f"Unknown target '{target}'. Choose from: {', '.join(TARGETS)}", err=True)
        raise typer.Exit(1)

    cfg = TARGETS[target]
    namespace = cfg["namespace"]
    pod_name = f"db-shell-{int(time.time())}"

    overrides = json.dumps(
        {
            "spec": {
                "restartPolicy": "Never",
                "containers": [
                    {
                        "name": pod_name,
                        "image": IMAGE,
                        "command": ["sh", "-c", f'exec psql "${cfg["db_url_env"]}"'],
                        "stdin": True,
                        "tty": True,
                        "envFrom": [{"secretRef": {"name": cfg["secret"]}}],
                    }
                ],
            }
        }
    )

    typer.echo(f"Launching pod '{pod_name}' in namespace '{namespace}'...", err=True)

    os.execvp(
        "kubectl",
        [
            "kubectl",
            "run",
            pod_name,
            f"--namespace={namespace}",
            f"--image={IMAGE}",
            "--restart=Never",
            "--override-type=merge",
            "--rm",
            "--stdin",
            "--tty",
            f"--overrides={overrides}",
        ],
    )


if __name__ == "__main__":
    app()
