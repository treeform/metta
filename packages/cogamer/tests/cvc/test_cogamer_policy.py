"""Unit tests for cvc.cogamer_policy."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cogamer.cvc.cogamer_policy import CvCAgentState, CvCPolicyImpl
from cogamer.cvc.proglet import Program


class _Messages:
    def create(self, **_kwargs) -> object:
        return object()


class _LLM:
    client = SimpleNamespace(messages=_Messages())

    def _extract_text(self, _response: object) -> str:
        return "{}"


def _policy_with_parser_result(parsed: dict) -> CvCPolicyImpl:
    programs = {
        "summarize": Program(executor="code", fn=lambda _gs: {}),
        "analyze": Program(
            executor="llm",
            system=lambda _summary: "prompt",
            parser=lambda _text: parsed,
        ),
    }
    return CvCPolicyImpl(None, agent_id=0, programs=programs, llm_executor=_LLM())


@pytest.mark.parametrize(
    ("parsed", "expected_role", "expected_objective"),
    [
        ({"analysis": "no directive"}, "aligner", "aligner_pressure"),
        (
            {"analysis": "pivot", "role": "scrambler", "objective": "resource_coverage"},
            "scrambler",
            "resource_coverage",
        ),
    ],
)
def test_llm_analyze_preserves_or_applies_role_and_objective(parsed, expected_role, expected_objective):
    policy = _policy_with_parser_result(parsed)
    engine = SimpleNamespace(_llm_role="aligner", _llm_objective="aligner_pressure")
    gs = SimpleNamespace(
        engine=engine,
        resource_bias="carbon",
        role="aligner",
        step_index=500,
    )
    state = CvCAgentState()

    policy._llm_analyze(gs, state)

    assert engine._llm_role == expected_role
    assert engine._llm_objective == expected_objective
    assert gs.role == expected_role
    assert "error" not in state.llm_log[-1]
