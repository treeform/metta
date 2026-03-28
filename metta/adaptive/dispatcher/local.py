"""Local dispatcher implementation for running jobs as subprocesses."""

import json
import logging
import os
import subprocess
import threading
from dataclasses import dataclass

from metta.adaptive.models import JobDefinition, JobTypes
from metta.adaptive.utils import get_display_id

logger = logging.getLogger(__name__)


@dataclass
class _LocalProcessState:
    process: subprocess.Popen[str]
    run_id: str
    gpu_ids: tuple[str, ...] = ()
    output_thread: threading.Thread | None = None


class LocalDispatcher:
    """Runs jobs as local subprocesses."""

    def __init__(
        self,
        capture_output: bool = True,
        visible_gpu_ids: list[str] | None = None,
    ):
        self._processes: dict[str, _LocalProcessState] = {}
        self._capture_output = capture_output
        self._visible_gpu_ids = tuple(self._discover_visible_gpu_ids() if visible_gpu_ids is None else visible_gpu_ids)

    def _reap_finished_processes(self):
        """Clean up finished subprocesses."""
        finished_pids = []
        for pid, state in self._processes.items():
            # poll() returns None if process is still running, returncode otherwise
            if state.process.poll() is not None:
                finished_pids.append(pid)
                logger.debug(f"Process {pid} finished with return code {state.process.returncode}")

        # Clean up finished processes
        for pid in finished_pids:
            state = self._processes.pop(pid)
            if state.output_thread and state.output_thread.is_alive():
                state.output_thread.join(timeout=1.0)

    def check_processes(self):
        """Check status of all processes."""
        self._reap_finished_processes()
        active_count = len(self._processes)
        if active_count > 0:
            logger.debug(f"Active subprocesses: {active_count}")
        return active_count

    def _stream_output(self, process: subprocess.Popen, run_id: str, pid: str):
        """Stream output from subprocess to logger."""
        assert process.stdout is not None
        try:
            # Read output line by line
            while True:
                line = process.stdout.readline()
                if not line:
                    # Check if process is still running
                    if process.poll() is not None:
                        break
                    continue

                line = line.strip()

                # Log to logger with appropriate prefix
                # Extract trial portion for cleaner display
                display_id = get_display_id(run_id)
                logger.info(f"[{display_id}] {line}")

        except Exception as e:
            logger.error(f"Error streaming output for PID {pid}: {e}", exc_info=True)

    def dispatch(self, job: JobDefinition) -> str:
        """Dispatch job locally as subprocess."""
        # Reap any finished processes first to prevent zombie accumulation
        self._reap_finished_processes()

        cmd_parts = self._build_command(job)
        env, assigned_gpu_ids = self._build_env(job)
        display_id = get_display_id(job.run_id)

        logger.info("Dispatching %s: %s", display_id, " ".join(cmd_parts))
        if assigned_gpu_ids:
            logger.info("Pinned %s to local GPU(s): %s", display_id, env["CUDA_VISIBLE_DEVICES"])

        try:
            # Configure subprocess output handling
            if self._capture_output:
                # Capture output for streaming and logging
                process = subprocess.Popen(
                    cmd_parts,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,  # Combine stderr with stdout
                    text=True,
                    bufsize=1,  # Line buffered
                    env=env,
                )
            else:
                # Production mode - discard output to avoid potential deadlock
                process = subprocess.Popen(
                    cmd_parts,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    env=env,
                )

            # Use PID as the dispatch_id
            pid = str(process.pid)
            state = _LocalProcessState(process=process, run_id=job.run_id, gpu_ids=assigned_gpu_ids or ())

            # Start output streaming thread if capturing output
            if self._capture_output:
                output_thread = threading.Thread(
                    target=self._stream_output,
                    args=(process, job.run_id, pid),
                    daemon=True,  # Daemon thread will be killed when main process exits
                )
                output_thread.start()
                state.output_thread = output_thread

            self._processes[pid] = state

            logger.info(f"Started {display_id} with PID {pid}")
            return pid

        except Exception as e:
            logger.error(f"Failed to start local run {job.run_id}: {e}", exc_info=True)
            raise

    def _build_command(self, job: JobDefinition) -> list[str]:
        cmd_parts = (
            ["./devops/run.sh", job.cmd]
            if job.type == JobTypes.LAUNCH_TRAINING
            else ["uv", "run", "./tools/run.py", job.cmd]
        )
        cmd_parts.extend(f"{k}={self._format_cli_value(v)}" for k, v in job.args.items())
        cmd_parts.extend(f"{k}={self._format_cli_value(v)}" for k, v in job.overrides.items())
        return cmd_parts

    def _build_env(self, job: JobDefinition) -> tuple[dict[str, str], tuple[str, ...] | None]:
        env = os.environ.copy()
        assigned_gpu_ids = self._assign_gpu_ids(job)
        if job.type == JobTypes.LAUNCH_TRAINING:
            env["NUM_GPUS"] = str(job.gpus)
            env["NUM_NODES"] = str(job.nodes)
        if assigned_gpu_ids:
            env["CUDA_VISIBLE_DEVICES"] = ",".join(assigned_gpu_ids)
        return env, assigned_gpu_ids

    def _assign_gpu_ids(self, job: JobDefinition) -> tuple[str, ...] | None:
        if job.type != JobTypes.LAUNCH_TRAINING or job.gpus <= 0 or not self._visible_gpu_ids:
            return None

        used_gpu_ids = {gpu_id for state in self._processes.values() for gpu_id in state.gpu_ids}
        free_gpu_ids = [gpu_id for gpu_id in self._visible_gpu_ids if gpu_id not in used_gpu_ids]
        if len(free_gpu_ids) < job.gpus:
            raise RuntimeError(
                f"Not enough free local GPUs for {job.run_id}: requested {job.gpus}, "
                f"available {len(free_gpu_ids)} out of {len(self._visible_gpu_ids)}"
            )
        return tuple(free_gpu_ids[: job.gpus])

    @staticmethod
    def _discover_visible_gpu_ids() -> list[str]:
        visible_devices = os.environ.get("CUDA_VISIBLE_DEVICES")
        if visible_devices is not None:
            return [device.strip() for device in visible_devices.split(",") if device.strip()]

        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return []

        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    @staticmethod
    def _format_cli_value(value: object) -> str:
        if isinstance(value, bool):
            return "True" if value else "False"
        if isinstance(value, (list, dict)):
            return json.dumps(value, separators=(",", ":"))
        return str(value)
