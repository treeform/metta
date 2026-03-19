from __future__ import annotations

import json
import threading
from collections.abc import Callable
from typing import Any

from cog_cyborg.memory import MemoryStore
from cog_cyborg.providers import CodeReviewRequest, CodeReviewResponse
from cog_cyborg.runtime.anthropic_pilot import AnthropicPilotSession
from cog_cyborg.runtime.streaming_controller import (
    StreamingAnthropicControllerBackend,
    StreamingAnthropicControllerServer,
)
from cog_cyborg.test_support import build_state
from mettagrid_sdk.sdk import LogRecord
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect as ws_connect
from websockets.sync.server import serve as ws_serve

from mettagrid.policy.policy import PolicyEpisodeContext


def _start_controller(handler: Callable) -> tuple[str, Callable[[], None]]:
    ready = threading.Event()
    holder: dict[str, object] = {}

    def run() -> None:
        with ws_serve(handler, "127.0.0.1", 0) as server:
            holder["server"] = server
            holder["port"] = server.socket.getsockname()[1]
            ready.set()
            server.serve_forever()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    ready.wait(timeout=2)
    assert "port" in holder

    def stop() -> None:
        server = holder["server"]
        assert server is not None
        server.shutdown()
        thread.join(timeout=2)

    return f"ws://127.0.0.1:{holder['port']}", stop


def _episode() -> PolicyEpisodeContext:
    return PolicyEpisodeContext(
        episode_id="ep-streaming-cyborg",
        agent_ids=(2,),
        observations_format=3,
        game_rule_actions=("noop", "move"),
    )


def _policy_source(note: str) -> str:
    return f'def step(sdk):\n    return {{"role": "miner", "objective": "resource_coverage", "note": "{note}"}}'


def _policy_env_payload() -> dict[str, Any]:
    return {
        "obs_features": [],
        "tags": [],
        "action_names": ["noop", "move"],
        "vibe_action_names": [],
        "num_agents": 1,
        "observation_shape": [1, 3],
        "egocentric_shape": [1, 1],
    }


class _FakeStreamingBackend:
    def __init__(self) -> None:
        self.requests: list[CodeReviewRequest] = []
        self.prepares: list[dict[str, Any]] = []
        self.steps: list[dict[str, Any]] = []
        self.closed_episode_ids: list[str] = []

    def __call__(self, request: CodeReviewRequest) -> CodeReviewResponse:
        self.requests.append(request)
        return CodeReviewResponse(
            action="policy",
            set_policy=_policy_source("streamed"),
            review_summary="updated",
        )

    def prepare_episode(self, *, episode: PolicyEpisodeContext, agent_id: int, policy_env_info: Any, goal: str) -> None:
        self.prepares.append(
            {
                "episode_id": episode.episode_id,
                "agent_id": agent_id,
                "policy_env_info": policy_env_info,
                "goal": goal,
            }
        )

    def record_step(
        self,
        *,
        step: int,
        prompt: str,
        current_objective: str,
        generation_count: int,
        last_generation_reason: str,
        policy_source: str | None,
        directive: dict[str, Any],
        success: bool,
        return_repr: str,
        error_type: str | None,
        error_message: str | None,
        logs: list[LogRecord],
        review_triggers: list[Any],
    ) -> None:
        self.steps.append(
            {
                "step": step,
                "prompt": prompt,
                "current_objective": current_objective,
                "generation_count": generation_count,
                "last_generation_reason": last_generation_reason,
                "policy_source": policy_source,
                "directive": directive,
                "success": success,
                "return_repr": return_repr,
                "error_type": error_type,
                "error_message": error_message,
                "logs": logs,
                "review_triggers": review_triggers,
            }
        )

    def close_episode(self, *, episode_id: str) -> None:
        self.closed_episode_ids.append(episode_id)


def test_streaming_controller_backend_round_trips_episode_step_and_review(cogsguard_env_info) -> None:
    received: list[dict[str, Any]] = []

    def handler(ws) -> None:
        try:
            while True:
                message = ws.recv()
                assert isinstance(message, str)
                payload = json.loads(message)
                received.append(payload)
                if payload["kind"] == "review_request":
                    ws.send(
                        json.dumps(
                            {
                                "kind": "review_response",
                                "request_id": payload["request_id"],
                                "response": {
                                    "action": "policy",
                                    "set_policy": _policy_source("remote"),
                                    "review_summary": "remote rewrite",
                                },
                            }
                        )
                    )
        except ConnectionClosed:
            return

    controller_url, stop_controller = _start_controller(handler)
    backend = StreamingAnthropicControllerBackend(controller_url=controller_url)
    episode = _episode()

    try:
        backend.prepare_episode(episode=episode, agent_id=2, policy_env_info=cogsguard_env_info, goal="win")
        backend.record_step(
            step=3,
            prompt="sdk prompt",
            current_objective="resource_coverage",
            generation_count=1,
            last_generation_reason="initial_generation",
            policy_source=_policy_source("local"),
            directive={"role": "miner", "objective": "resource_coverage", "note": "local"},
            success=True,
            return_repr="{'role': 'miner'}",
            error_type=None,
            error_message=None,
            logs=[LogRecord(level="info", message="startup", step=3)],
            review_triggers=[],
        )
        response = backend(
            CodeReviewRequest(
                agent_id=2,
                step=3,
                goal="win",
                trigger_name="initial_generation",
                prompt="Plan the opening.",
            )
        )
        backend.close_episode()
    finally:
        stop_controller()

    assert response.set_policy == _policy_source("remote")
    assert [payload["kind"] for payload in received] == ["episode_hello", "step", "review_request", "episode_done"]
    assert received[0]["episode_id"] == episode.episode_id
    assert received[0]["agent_id"] == 2
    assert received[1]["directive"]["note"] == "local"
    assert received[1]["prompt"] == "sdk prompt"
    assert received[2]["request"]["prompt"] == "Plan the opening."


def test_streaming_controller_server_replies_to_review_requests() -> None:
    requests: list[CodeReviewRequest] = []
    server = StreamingAnthropicControllerServer(
        review_backend=lambda request: requests.append(request)
        or CodeReviewResponse(
            action="policy",
            set_policy=_policy_source("server"),
            review_summary="server rewrite",
        )
    )
    controller_url, stop_controller = _start_controller(server.handle_connection)

    try:
        with ws_connect(controller_url) as ws:
            ws.send(
                json.dumps(
                    {
                        "kind": "episode_hello",
                        "episode_id": "ep-1",
                        "agent_id": 4,
                        "observations_format": 3,
                        "game_rule_actions": ["noop", "move"],
                        "policy_env": _policy_env_payload(),
                        "goal": "win",
                    }
                )
            )
            ws.send(
                json.dumps(
                    {
                        "kind": "review_request",
                        "request_id": "req-1",
                        "request": {
                            "agent_id": 4,
                            "step": 1,
                            "goal": "win",
                            "trigger_name": "initial_generation",
                            "prompt": "Write the opening.",
                        },
                    }
                )
            )
            raw_response = ws.recv()
            assert isinstance(raw_response, str)
            payload = json.loads(raw_response)
            assert payload["kind"] == "review_response"
            assert payload["request_id"] == "req-1"
            assert payload["response"]["set_policy"] == _policy_source("server")
    finally:
        stop_controller()

    assert len(requests) == 1
    assert requests[0].prompt == "Write the opening."


def test_streaming_controller_server_returns_failure_response_when_backend_raises() -> None:
    def _raise_backend(request: CodeReviewRequest) -> CodeReviewResponse:
        _ = request
        raise RuntimeError("boom")

    server = StreamingAnthropicControllerServer(review_backend=_raise_backend)
    controller_url, stop_controller = _start_controller(server.handle_connection)

    try:
        with ws_connect(controller_url) as ws:
            ws.send(
                json.dumps(
                    {
                        "kind": "episode_hello",
                        "episode_id": "ep-1",
                        "agent_id": 4,
                        "observations_format": 3,
                        "game_rule_actions": ["noop", "move"],
                        "policy_env": {
                            "obs_features": [],
                            "tags": [],
                            "action_names": ["noop", "move"],
                            "vibe_action_names": [],
                            "num_agents": 1,
                            "observation_shape": [1, 3],
                            "egocentric_shape": [1, 1],
                        },
                        "goal": "win",
                    }
                )
            )
            ws.send(
                json.dumps(
                    {
                        "kind": "review_request",
                        "request_id": "req-1",
                        "request": {
                            "agent_id": 4,
                            "step": 1,
                            "goal": "win",
                            "trigger_name": "initial_generation",
                            "prompt": "Write the opening.",
                        },
                    }
                )
            )
            raw_response = ws.recv()
            assert isinstance(raw_response, str)
            payload = json.loads(raw_response)
            assert payload["kind"] == "review_response"
            assert payload["response"]["action"] == "none"
            assert payload["response"]["metadata"]["review_error"] == "RuntimeError: boom"
    finally:
        stop_controller()


def test_anthropic_pilot_session_forwards_streaming_lifecycle(cogsguard_env_info) -> None:
    backend = _FakeStreamingBackend()
    session = AnthropicPilotSession(backend=backend)
    episode = _episode()

    session.prepare_episode(episode, agent_id=2, policy_env_info=cogsguard_env_info)
    directive = session.directive_for_state(build_state(step=1, agent_id=2), memory=MemoryStore())
    session.close_episode(episode, agent_id=2)

    assert directive.note == "streamed"
    assert backend.prepares == [
        {
            "episode_id": episode.episode_id,
            "agent_id": 2,
            "policy_env_info": cogsguard_env_info,
            "goal": session._goal,
        }
    ]
    assert len(backend.requests) == 1
    assert backend.requests[0].trigger_name == "initial_generation"
    assert backend.requests[0].step == 0
    assert len(backend.steps) == 1
    assert backend.steps[0]["step"] == 1
    assert backend.steps[0]["generation_count"] == 1
    assert backend.steps[0]["directive"]["note"] == "streamed"
    assert backend.closed_episode_ids == [episode.episode_id]
