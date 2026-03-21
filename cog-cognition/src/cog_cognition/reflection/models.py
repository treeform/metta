from __future__ import annotations

from mettagrid_sdk.sdk import GridPosition
from pydantic import BaseModel, Field


class TacticalBelief(BaseModel):
    belief_type: str
    summary: str
    confidence: float
    evidence_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    role_context: str | None = None
    importance: float = 0.0
    region_id: str | None = None
    location: GridPosition | None = None


class ArtifactExperienceSummary(BaseModel):
    agent_id: int
    total_steps: int
    total_reviews: int
    policy_updates: int
    plan_updates: int
    scratchpad_updates: int
    repeated_logs: list[str] = Field(default_factory=list)
    repeated_triggers: list[str] = Field(default_factory=list)
    notable_successes: list[str] = Field(default_factory=list)
    notable_failures: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)

    def render_markdown(self) -> str:
        lines = [
            f"# Experience Summary: agent-{self.agent_id}",
            f"- total_steps: {self.total_steps}",
            f"- total_reviews: {self.total_reviews}",
            f"- policy_updates: {self.policy_updates}",
            f"- plan_updates: {self.plan_updates}",
            f"- scratchpad_updates: {self.scratchpad_updates}",
        ]
        if self.repeated_logs:
            lines.append("## Repeated Logs")
            lines.extend(f"- {item}" for item in self.repeated_logs)
        if self.repeated_triggers:
            lines.append("## Repeated Triggers")
            lines.extend(f"- {item}" for item in self.repeated_triggers)
        if self.notable_successes:
            lines.append("## Notable Successes")
            lines.extend(f"- {item}" for item in self.notable_successes)
        if self.notable_failures:
            lines.append("## Notable Failures")
            lines.extend(f"- {item}" for item in self.notable_failures)
        if self.recommended_next_steps:
            lines.append("## Recommended Next Steps")
            lines.extend(f"- {item}" for item in self.recommended_next_steps)
        return "\n".join(lines)
