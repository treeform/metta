from __future__ import annotations

from typing import Any

from cog_cyborg.policy.pilot_base import CogletPolicy, CyborgCogPolicy
from cog_cyborg.runtime.anthropic_pilot import AnthropicPilotSession

__all__ = [
    "AnthropicCyborgPolicy",
    "AnthropicCogletPolicy",
    "AnthropicPilotSession",
]


class AnthropicCogletPolicy(CogletPolicy):
    pass


class AnthropicCyborgPolicy(CyborgCogPolicy):
    short_names = ["anthropic-cyborg", "claude-cyborg", "cyborg-anthropic"]
    _session_class = AnthropicPilotSession
    _agent_policy_class = AnthropicCogletPolicy
    _background_reviews_default = True

    def _provider_session_kwargs(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        return {
            "api_key": kwargs.get("api_key"),
            "api_key_file": kwargs.get("api_key_file"),
            "anthropic_api_key": kwargs.get("anthropic_api_key"),
            "anthropic_api_key_file": kwargs.get("anthropic_api_key_file"),
        }
