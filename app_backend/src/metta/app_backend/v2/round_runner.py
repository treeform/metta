from __future__ import annotations

import asyncio
import logging

from metta.app_backend.health_server import start_health_server, update_heartbeat
from metta.app_backend.otel.metrics import init_meter_provider
from metta.app_backend.v2.pipeline import run_round_runner_forever
from metta.app_backend.v2.post_generation_loop import run_post_generation_forever
from metta.app_backend.v2.seed import seed
from metta.common.otel.tracing import init_otel_tracing
from metta.common.util.log_config import init_logging, suppress_noisy_logs

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_SECONDS = 10


async def _heartbeat_loop() -> None:
    while True:
        update_heartbeat()
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)


async def _run() -> None:
    await seed()
    await asyncio.gather(_heartbeat_loop(), run_round_runner_forever(), run_post_generation_forever())


def main() -> None:
    init_logging()
    suppress_noisy_logs()
    init_meter_provider()
    init_otel_tracing(service_name="round-runner")
    start_health_server(port=8083)
    asyncio.run(_run())


if __name__ == "__main__":
    main()
