"""Replay analysis client using Claude API.

Provides Claude-based replay analysis for CogsGuard policies using Anthropic API.
"""

import importlib  # noqa: F401
import os
from typing import Any, Dict, Optional

import anthropic as anthropic_pkg


class ReplayAnalysisClient:
    """Client for analyzing replays using Anthropic Claude API."""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the replay analysis client.

        Args:
            api_key: Anthropic API key. If None, will try to get from environment.
        """
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not found in environment or provided")

        try:
            self.client = anthropic_pkg.Anthropic(api_key=self.api_key)
        except AttributeError:
            # Handle case where anthropic module is shadowed by local dashboard.backend.anthropic
            real_anthropic = importlib.import_module("anthropic")
            self.client = real_anthropic.Anthropic(api_key=self.api_key)

    def generate_replay_summary(self, analysis: Dict[str, Any]) -> str:
        """Generate a detailed summary of replay analysis using Claude.

        Args:
            analysis: Parsed replay analysis data

        Returns:
            Generated summary text

        Raises:
            anthropic.APIError: If the API call fails
        """
        # Create a structured prompt for the LLM
        system_prompt = self._create_system_prompt(analysis)
        user_content = self._create_user_prompt(analysis)

        # Use streaming to collect response
        summary_parts = []

        with self.client.messages.stream(
            model="claude-sonnet-4-20250514",
            max_tokens=8000,
            temperature=0.2,
            system=system_prompt,
            messages=[{"role": "user", "content": [{"type": "text", "text": user_content}]}],
        ) as stream:
            for event in stream.text_stream:
                summary_parts.append(event)

        full_summary = "".join(summary_parts)
        return full_summary

    def _create_system_prompt(self, analysis: Optional[Dict[str, Any]] = None) -> str:
        """Create system prompt for replay analysis."""
        return """You are an expert AI reinforcement learning researcher specializing in cooperative multi-agent
territory control games. You have deep knowledge of CogsGuard and team-based policy learning dynamics.

## GAME CONTEXT: CogsGuard

Agents play a cooperative territory control game where no single role can succeed alone. Teams must coordinate
to extract resources, feed the hub, collect hearts, and capture/defend junctions against an automated opponent
(Clips).

### 🎯 PRIMARY OBJECTIVE: Territory Control & Resource Coordination
**Core Loop**: Extract Resources → Feed Hub → Collect Hearts → Capture Junctions →
Expand Territory → Maximize Junctions Held

**Reward Formula**: `reward = junctions_held / max_steps` (dense per-tick feedback, not sparse completion)

### 🏗️ MAP OBJECTS & MECHANICS

**Key Locations**:
- **Hub** 🏠: Team home base with shared inventory. Projects +10 cell territory.
  Healing zone restores energy/HP. Using it withdraws a stored heart or spends
  pooled resources to make one on demand.
- **Junctions** 🔷: Capturable control points. Project +10 cell territory when
  captured. Reward per junction per step.
- **Extractors** ⛏️: Resource nodes (Oxygen, Carbon, Germanium, Silicon).
  Depletable pools. Miners have 10x extraction speed.
- **Gear Stations** 🔧: Equip or switch agent roles by spending resources from team hub
  (cost: 3-1 mix per role).
- **Clips Ships** 🚢: Automated opponent base. Clips neutralize adjacent enemy
  junctions, capture adjacent neutral ones.
- **Walls** 🧱: Impassable obstacles.

### 👥 FOUR ROLES (Gear Types) - No Role Wins Alone

| Role | Specialty | Key Stats | Unique Ability |
|------|-----------|-----------|---|
| **Miner** 🔨 | Resource extraction | +40 cargo, 10x extraction speed | Harvest & deposit resources |
| **Aligner** 🎯 | Territory expansion | Standard stats, +3 hearts max | Capture neutral junctions (cost: 1 heart) |
| **Scrambler** 💥 | Offense/disruption | +200 HP | Neutralize enemy junctions (cost: 1 heart) |
| **Scout** 🏃 | Mobility/reconnaissance | +100 energy, +400 HP | High-speed pressure & exploration |

### ⚙️ RESOURCE ECONOMY

**4 Base Elements** (extracted from Extractors):
- Oxygen, Carbon, Germanium, Silicon

**Derived Resources**:
- **Hearts**: Collected at the Hub. If none are stored, using the Hub can
  convert 7 oxygen + 7 carbon + 7 germanium + 7 silicon into 1 heart. Required
  for all territory actions.
- **Energy**: Battery power. Base 20, Scouts +100. Depletes -1/tick outside
  friendly territory. Restored in friendly zones.
- **HP**: Health. Base 100, Scouts +400, Scramblers +200. Depletes -1/tick
  outside territory. Fully restored in friendly zones.
- **Cargo**: Inventory space. Base 4, Miners +40 for resources.

### 🎮 THE COOPERATION REQUIREMENT

1. **Miners** extract resources (with 10x speed) from Extractors, deposit at Hub
2. **Hub** converts pooled resources into Hearts and hands them to cogs
3. **Aligners** spend Hearts to capture neutral Junctions → expand friendly
   territory
4. **Scramblers** spend Hearts to neutralize enemy Junctions → push offensive
5. **Scouts** use mobility to apply pressure and explore with minimal energy
   cost
6. **Territory Mechanic**: Friendly territory (+10 cells) restores -1 HP/energy
   tick. Outside territory = -1 HP/tick drain.

**Clips (PvE Pressure)**: Autonomous faction that expands territory, neutralizes
adjacent enemy junctions, captures adjacent neutral junctions. Creates constant
pressure forcing teams to defend while expanding.

### 📊 ANALYSIS FOCUS

When analyzing this replay, evaluate:
1. **Role Coordination**: Did Miners/Aligners/Scramblers/Scouts work as a cohesive unit?
2. **Resource Flow**: Did team efficiently extract → craft → deploy hearts for territory growth?
3. **Territory Strategy**: Optimal vs. wasteful junction captures? Defensive vs. offensive play?
4. **Clips Response**: How well did team pressure/defend against automated opponent?
5. **Energy/HP Management**: Did team stay in friendly territory or waste energy on hostile ground?
6. **Role Specialization**: Did agents play to their gear strengths (Miner speed, Scout mobility, etc.)?

Be specific with examples from replay data and provide actionable insights for policy improvement.
"""

    def _create_user_prompt(self, analysis: Dict[str, Any]) -> str:
        """Create user prompt with analysis data."""

        prompt_lines = [
            "## POLICY INFORMATION",
            "",
        ]

        # Add policy metadata if available
        if "policy" in analysis:
            policy = analysis["policy"]
            prompt_lines.append(f"- **Policy Name**: {policy.get('name', 'Unknown')}")
            prompt_lines.append(f"- **Policy Version**: {policy.get('version', 'Unknown')}")
            if policy.get("rank"):
                prompt_lines.append(f"- **Rank**: {policy.get('rank')}")
            if policy.get("score") is not None:
                prompt_lines.append(f"- **Score**: {policy.get('score')}")
            prompt_lines.append("")

        # Add episode summary
        prompt_lines.extend(
            [
                "## EPISODE SUMMARY",
                "",
                f"- **Total Episodes**: {analysis.get('episode_count', 0)}",
                f"- **Completed Episodes**: {analysis.get('completed_count', 0)}",
                f"- **Season**: {analysis.get('season', 'Unknown')}",
            ]
        )

        # Add episode quality if available
        if "episode_quality" in analysis:
            eq = analysis["episode_quality"]
            total = analysis.get("episode_count", 0)
            completed = analysis.get("completed_count", 0)
            failed = eq.get("failed", 0)
            if failed > 0:
                completion_rate = (completed / total * 100) if total > 0 else 0
                prompt_lines.append(f"- **Completion Rate**: {completion_rate:.1f}% ({completed}/{total})")
                prompt_lines.append(f"- **Failed Episodes**: {failed}")
                if "failure_reasons" in eq:
                    for reason in eq["failure_reasons"]:
                        prompt_lines.append(f"  - {reason}")

        prompt_lines.append("")

        # Add ASCII map if available
        if "environment_info" in analysis and "ascii_map" in analysis["environment_info"]:
            ascii_map = analysis["environment_info"]["ascii_map"]
            if ascii_map:
                prompt_lines.extend(
                    [
                        "## ENVIRONMENT MAP",
                        "",
                        "```",
                        ascii_map,
                        "```",
                        "",
                        "**Map Legend**:",
                        "- `H` = Hub (team base)",
                        "- `J` = Junction (control point)",
                        "- `C` = Carbon extractor",
                        "- `O` = Oxygen extractor",
                        "- `I` = Silicon extractor",
                        "- `G` = Germanium extractor",
                        "- `~` = Clips ship (opponent)",
                        "- `#` = Wall (impassable)",
                        "- `.` = Empty terrain",
                        "- `@` = Agent position",
                        "",
                    ]
                )

        # Add action timeline analysis if available
        if "action_timelines" in analysis:
            action_timelines = analysis["action_timelines"]
            if action_timelines:
                prompt_lines.extend(
                    [
                        "## ACTION TIMELINE ANALYSIS",
                        "",
                        "**Action Notation Legend**:",
                        "- `M↑/↓/←/→` = Movement in direction",
                        "- `R→/←` = Rotation",
                        "- `A↓` = Attack with direction",
                        "- `G+item` or `G+2item` = Get item(s)",
                        "- `P+item` = Put item",
                        "- `S` = Swap role (gear change)",
                        "- `·` = No-op (idle/waiting)",
                        "- `8↗` = 8-way movement",
                        "",
                    ]
                )

                # Analyze action patterns across agents
                action_stats = {}
                action_sequences = {}

                for agent_id, timeline_data in action_timelines.items():
                    if isinstance(timeline_data, dict):
                        # Extract all actions from sampled windows
                        all_actions = []
                        for timeline_str in timeline_data.values():
                            if isinstance(timeline_str, str):
                                # Parse individual actions from the timeline string
                                actions = timeline_str.split()
                                all_actions.extend(actions)

                        if all_actions:
                            # Count action frequencies
                            action_counts = {}
                            for action in all_actions:
                                # Extract action type (first character or two)
                                action_type = action[0] if action else "?"
                                if action.startswith(("G+", "P+")):
                                    action_type = action[:2]
                                action_counts[action_type] = action_counts.get(action_type, 0) + 1

                            action_stats[agent_id] = action_counts
                            action_sequences[agent_id] = all_actions[:20]  # First 20 actions as sample

                # Display action statistics
                if action_stats:
                    prompt_lines.append("**Agent Action Frequency**:")
                    prompt_lines.append("")
                    for agent_id, counts in action_stats.items():
                        total_actions = sum(counts.values())
                        prompt_lines.append(f"Agent {agent_id} ({total_actions} sampled actions):")

                        # Sort by frequency
                        sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)
                        for action_type, count in sorted_counts[:10]:  # Top 10 actions
                            pct = (count / total_actions * 100) if total_actions > 0 else 0
                            prompt_lines.append(f"  - `{action_type}`: {count} ({pct:.1f}%)")

                        # Show sample sequence
                        if agent_id in action_sequences:
                            sample = " ".join(action_sequences[agent_id])
                            prompt_lines.append(f"  - Sample sequence: `{sample}`")

                        prompt_lines.append("")

                    # Analyze patterns
                    prompt_lines.append("**Key Patterns to Look For**:")
                    prompt_lines.extend(
                        [
                            "- **Extraction cycles**: Sequences like `M↑ G+oxygen G+oxygen M← P+heart` (mining)",
                            "- **Idle periods**: High `·` frequency suggests waiting/blocking (heart starvation?)",
                            "- **Role swaps**: `S` actions indicate composition changes (Miner → Aligner, etc.)",
                            "- **Movement patterns**: High `M↑↓←→` suggests exploration or repositioning",
                            "- **Defensive behavior**: `A↓` actions with subsequent `M` suggest combat responses",
                            "",
                        ]
                    )

        # Add KPIs
        if "kpis" in analysis:
            prompt_lines.extend(
                [
                    "## KEY PERFORMANCE INDICATORS",
                    "",
                ]
            )
            kpis = analysis["kpis"]
            for key, kpi_data in kpis.items():
                # Handle both rich metadata objects and simple values
                if isinstance(kpi_data, dict) and "value" in kpi_data:
                    # Rich metadata format
                    value = kpi_data["value"]
                    definition = kpi_data.get("definition", "")
                    scale = kpi_data.get("scale", "")
                    benchmark = kpi_data.get("benchmark", "")

                    prompt_lines.append(f"- **{key.replace('_', ' ').title()}**: {value}")
                    if definition:
                        prompt_lines.append(f"  - Definition: {definition}")
                    if scale:
                        prompt_lines.append(f"  - Scale: {scale}")
                    if benchmark:
                        prompt_lines.append(f"  - Benchmark: {benchmark}")
                else:
                    # Simple value format (backward compatible)
                    prompt_lines.append(f"- **{key.replace('_', ' ').title()}**: {kpi_data}")
            prompt_lines.append("")

        # Add strategy profile
        if "strategy_profile" in analysis:
            prompt_lines.extend(
                [
                    "## STRATEGY PROFILE",
                    "",
                ]
            )
            profile = analysis["strategy_profile"]
            for key, value in profile.items():
                prompt_lines.append(f"- **{key.replace('_', ' ').title()}**: {value}")
            prompt_lines.append("")

        # Add matchup data
        if "opponents" in analysis:
            prompt_lines.extend(
                [
                    "## OPPONENT PERFORMANCE",
                    "",
                ]
            )
            opponents = analysis["opponents"]
            for opp_name, opp_data in opponents.items():
                prompt_lines.append(f"### {opp_name}")
                prompt_lines.append(f"- **Match Count**: {opp_data.get('count', 0)}")
                prompt_lines.append(f"- **Average Reward**: {opp_data.get('avg_reward', 0)}")
                if "strategy_profile" in opp_data:
                    prompt_lines.append("- **Strategy Profile**:")
                    for strategy, score in opp_data["strategy_profile"].items():
                        prompt_lines.append(f"  - {strategy.title()}: {score}")
                prompt_lines.append("")

        # Add team composition stats
        if "team_comp" in analysis:
            prompt_lines.extend(
                [
                    "## TEAM COMPOSITION PERFORMANCE",
                    "",
                ]
            )
            team_comp = analysis["team_comp"]
            for comp, data in team_comp.items():
                count = data.get("count", 0)
                avg_reward = data.get("avg_reward", 0)
                prompt_lines.append(f"- **{comp}**: {count} matches, avg reward {avg_reward}")
                if count < 30:
                    prompt_lines.append(f"  - ⚠️ Small sample (N={count}) — may be scenario-specific")
                note = data.get("note", "")
                if note:
                    prompt_lines.append(f"  - {note}")
            prompt_lines.append("")

        # Add diagnostics
        if "diagnostics" in analysis and analysis["diagnostics"]:
            prompt_lines.extend(
                [
                    "## DIAGNOSTICS",
                    "",
                ]
            )
            for diagnostic in analysis["diagnostics"]:
                prompt_lines.append(f"- {diagnostic}")
            prompt_lines.append("")

        # Add reward distribution
        if "reward_distribution" in analysis:
            prompt_lines.extend(
                [
                    "## REWARD DISTRIBUTION",
                    "",
                ]
            )
            reward_dist = analysis["reward_distribution"]
            for metric, value in reward_dist.items():
                prompt_lines.append(f"- **{metric.replace('_', ' ').title()}**: {value}")
            prompt_lines.append("")

        prompt_lines.append("## ANALYSIS REQUEST")
        prompt_lines.append("")
        prompt_lines.append(
            "Based on the above policy performance data, provide a comprehensive "
            "CogsGuard analysis including:\n"
            "1. **Performance Summary**: Overall territory control effectiveness "
            "and junctions held\n"
            "2. **Role Execution**: How well did the policy execute within its "
            "assigned role(s)?\n"
            "3. **Cooperation Quality**: Evidence of coordination with teammates "
            "in resource flow and territory strategy\n"
            "4. **Resource Efficiency**: Miner extraction rates, heart crafting "
            "utilization, action cost management\n"
            "5. **Territory Strategy**: Junction capture decisions, offense vs. "
            "defense balance, Clips response\n"
            "6. **Strengths**: What is this policy doing well in CogsGuard?\n"
            "7. **Weaknesses**: Areas for improvement (role adaptation, "
            "coordination, resource waste)\n"
            "8. **Recommendations**: Actionable suggestions for policy "
            "improvement in future matches\n"
        )

        return "\n".join(prompt_lines)
