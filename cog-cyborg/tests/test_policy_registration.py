from __future__ import annotations

from cog_cyborg.policy import CogletPolicy, CyborgCogPolicy
from cog_cyborg.policy.anthropic_pilot import (
    AnthropicCogletPolicy,
    AnthropicCyborgPolicy,
)
from cog_cyborg.policy.openai_pilot import OpenAICogletPolicy, OpenAICyborgPolicy
from mettagrid.policy.loader import resolve_policy_class_path


def test_provider_policies_use_coglet_and_cyborg_cog_base_names() -> None:
    assert issubclass(AnthropicCogletPolicy, CogletPolicy)
    assert issubclass(OpenAICogletPolicy, CogletPolicy)
    assert issubclass(AnthropicCyborgPolicy, CyborgCogPolicy)
    assert issubclass(OpenAICyborgPolicy, CyborgCogPolicy)


def test_anthropic_cyborg_policy_short_names_resolve() -> None:
    assert (
        resolve_policy_class_path("anthropic-cyborg")
        == "cog_cyborg.policy.anthropic_pilot.AnthropicCyborgPolicy"
    )
    assert (
        resolve_policy_class_path("claude-cyborg")
        == "cog_cyborg.policy.anthropic_pilot.AnthropicCyborgPolicy"
    )
    assert (
        resolve_policy_class_path("cyborg-anthropic")
        == "cog_cyborg.policy.anthropic_pilot.AnthropicCyborgPolicy"
    )


def test_openai_cyborg_policy_short_names_resolve() -> None:
    assert (
        resolve_policy_class_path("openai-cyborg")
        == "cog_cyborg.policy.openai_pilot.OpenAICyborgPolicy"
    )
    assert (
        resolve_policy_class_path("gpt-cyborg")
        == "cog_cyborg.policy.openai_pilot.OpenAICyborgPolicy"
    )
    assert (
        resolve_policy_class_path("cyborg-openai")
        == "cog_cyborg.policy.openai_pilot.OpenAICyborgPolicy"
    )
