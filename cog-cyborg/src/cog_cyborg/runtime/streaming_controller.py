from __future__ import annotations

import argparse
import json
import threading
import uuid
from collections.abc import Callable
from typing import Any, Literal

from mettagrid_sdk.sdk import LogRecord, ReviewTrigger
from pydantic import BaseModel
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect as ws_connect
from websockets.sync.server import ServerConnection
from websockets.sync.server import serve as ws_serve

from cog_cyborg.providers import CodeReviewRequest, CodeReviewResponse, coerce_code_review_response
from cog_cyborg.runtime.anthropic_pilot import build_anthropic_review_backend
from mettagrid.policy.policy import PolicyEpisodeContext
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

CONNECT_TIMEOUT_SECONDS = 5.0


class EpisodeHelloMessage(BaseModel):
    kind: Literal["episode_hello"] = "episode_hello"
    episode_id: str
    agent_id: int
    observations_format: int
    game_rule_actions: list[str]
    policy_env: PolicyEnvInterface
    goal: str


class StepEventMessage(BaseModel):
    kind: Literal["step"] = "step"
    episode_id: str
    agent_id: int
    step: int
    prompt: str
    current_objective: str
    generation_count: int
    last_generation_reason: str
    policy_source: str | None = None
    directive: dict[str, Any]
    success: bool
    return_repr: str
    error_type: str | None = None
    error_message: str | None = None
    logs: list[LogRecord]
    review_triggers: list[ReviewTrigger]


class ReviewRequestMessage(BaseModel):
    kind: Literal["review_request"] = "review_request"
    request_id: str
    request: CodeReviewRequest


class ReviewResponseMessage(BaseModel):
    kind: Literal["review_response"] = "review_response"
    request_id: str
    response: CodeReviewResponse


class EpisodeDoneMessage(BaseModel):
    kind: Literal["episode_done"] = "episode_done"
    episode_id: str
    agent_id: int


Message = EpisodeHelloMessage | StepEventMessage | ReviewRequestMessage | ReviewResponseMessage | EpisodeDoneMessage


def _parse_message(raw_message: str) -> Message:
    payload = json.loads(raw_message)
    kind = payload["kind"]
    if kind == "episode_hello":
        return EpisodeHelloMessage.model_validate(payload)
    if kind == "step":
        return StepEventMessage.model_validate(payload)
    if kind == "review_request":
        return ReviewRequestMessage.model_validate(payload)
    if kind == "review_response":
        return ReviewResponseMessage.model_validate(payload)
    if kind == "episode_done":
        return EpisodeDoneMessage.model_validate(payload)
    raise ValueError(f"Unsupported controller message kind: {kind}")


class StreamingAnthropicControllerBackend:
    def __init__(
        self,
        *,
        controller_url: str,
        controller_api_key: str | None = None,
        controller_connect_timeout_seconds: float | str = CONNECT_TIMEOUT_SECONDS,
    ) -> None:
        self._controller_url = controller_url
        self._controller_api_key = controller_api_key
        self._controller_connect_timeout_seconds = float(controller_connect_timeout_seconds)
        self._lock = threading.Lock()
        self._ws = None
        self._episode_id: str | None = None
        self._agent_id: int | None = None

    def prepare_episode(
        self,
        *,
        episode: PolicyEpisodeContext,
        agent_id: int,
        policy_env_info: PolicyEnvInterface,
        goal: str,
    ) -> None:
        self.close_episode()
        additional_headers = None
        if self._controller_api_key is not None:
            additional_headers = [("Authorization", f"Bearer {self._controller_api_key}")]
        self._ws = ws_connect(
            self._controller_url,
            open_timeout=self._controller_connect_timeout_seconds,
            additional_headers=additional_headers,
        )
        self._episode_id = episode.episode_id
        self._agent_id = agent_id
        self._send_message(
            EpisodeHelloMessage(
                episode_id=episode.episode_id,
                agent_id=agent_id,
                observations_format=episode.observations_format,
                game_rule_actions=list(episode.game_rule_actions),
                policy_env=policy_env_info,
                goal=goal,
            )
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
        review_triggers: list[ReviewTrigger],
    ) -> None:
        self._send_message(
            StepEventMessage(
                episode_id=self._required_episode_id(),
                agent_id=self._required_agent_id(),
                step=step,
                prompt=prompt,
                current_objective=current_objective,
                generation_count=generation_count,
                last_generation_reason=last_generation_reason,
                policy_source=policy_source,
                directive=directive,
                success=success,
                return_repr=return_repr,
                error_type=error_type,
                error_message=error_message,
                logs=logs,
                review_triggers=review_triggers,
            )
        )

    def close_episode(self, *, episode_id: str | None = None) -> None:
        if self._ws is None or self._episode_id is None or self._agent_id is None:
            self._ws = None
            self._episode_id = None
            self._agent_id = None
            return
        resolved_episode_id = self._episode_id if episode_id is None else episode_id
        self._send_message(EpisodeDoneMessage(episode_id=resolved_episode_id, agent_id=self._agent_id))
        self._ws.close()
        self._ws = None
        self._episode_id = None
        self._agent_id = None

    def __call__(self, request: CodeReviewRequest) -> CodeReviewResponse:
        request_id = str(uuid.uuid4())
        self._send_message(ReviewRequestMessage(request_id=request_id, request=request))
        while True:
            response = self._receive_message()
            if not isinstance(response, ReviewResponseMessage):
                continue
            if response.request_id != request_id:
                continue
            return coerce_code_review_response(response.response)

    def _send_message(self, message: BaseModel) -> None:
        ws = self._required_ws()
        payload = message.model_dump_json(exclude_none=True)
        with self._lock:
            ws.send(payload)

    def _receive_message(self) -> Message:
        ws = self._required_ws()
        with self._lock:
            raw_message = ws.recv()
        if not isinstance(raw_message, str):
            raise ValueError("Controller returned non-text websocket payload")
        return _parse_message(raw_message)

    def _required_ws(self):
        if self._ws is None:
            raise ValueError("Streaming controller backend is not connected; call prepare_episode first")
        return self._ws

    def _required_episode_id(self) -> str:
        if self._episode_id is None:
            raise ValueError("Streaming controller backend is missing episode context")
        return self._episode_id

    def _required_agent_id(self) -> int:
        if self._agent_id is None:
            raise ValueError("Streaming controller backend is missing agent context")
        return self._agent_id


class StreamingAnthropicControllerServer:
    def __init__(
        self,
        *,
        review_backend: Callable[[CodeReviewRequest], CodeReviewResponse],
        on_step: Callable[[StepEventMessage], None] | None = None,
    ) -> None:
        self._review_backend = review_backend
        self._on_step = on_step

    def handle_connection(self, websocket: ServerConnection) -> None:
        try:
            while True:
                raw_message = websocket.recv()
                if not isinstance(raw_message, str):
                    continue
                message = _parse_message(raw_message)
                if isinstance(message, StepEventMessage):
                    if self._on_step is not None:
                        self._on_step(message)
                    continue
                if isinstance(message, ReviewRequestMessage):
                    try:
                        response = self._review_backend(message.request)
                    except Exception as exc:
                        review_error = f"{type(exc).__name__}: {exc}"
                        response = CodeReviewResponse(
                            action="none",
                            review_summary=f"Review failed: {review_error}",
                            metadata={"review_error": review_error},
                        )
                    websocket.send(
                        ReviewResponseMessage(request_id=message.request_id, response=response).model_dump_json(
                            exclude_none=True
                        )
                    )
                    continue
                if isinstance(message, EpisodeDoneMessage):
                    return
        except ConnectionClosed:
            return


def serve_streaming_controller(
    *,
    host: str,
    port: int,
    review_backend: Callable[[CodeReviewRequest], CodeReviewResponse],
) -> None:
    server = StreamingAnthropicControllerServer(review_backend=review_backend)
    with ws_serve(server.handle_connection, host, port) as websocket_server:
        websocket_server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run an Anthropic-backed streaming controller server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--api-key-file", default=None)
    parser.add_argument("--anthropic-api-key", default=None)
    parser.add_argument("--anthropic-api-key-file", default=None)
    parser.add_argument("--max-tokens", type=int, default=2200)
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()
    review_backend = build_anthropic_review_backend(
        model=args.model,
        api_key=args.api_key,
        api_key_file=args.api_key_file,
        anthropic_api_key=args.anthropic_api_key,
        anthropic_api_key_file=args.anthropic_api_key_file,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
    )
    serve_streaming_controller(host=args.host, port=args.port, review_backend=review_backend)


if __name__ == "__main__":
    main()
