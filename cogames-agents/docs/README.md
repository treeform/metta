# cogames-agents Documentation

This directory mixes current reference docs with historical investigations and
analysis logs. Treat current reference docs as maintained project truth. Treat
dated investigation docs as evidence from a particular run or branch; verify
their claims against current code before using them as instructions.

## Current References

- [Package README](../README.md): package overview, current policy registry,
  Cyborg framework pointers, and common workflows.
- [Scripted Agent Registry](scripted-agent-registry.md): current
  `metta://policy/<short_name>` names discovered from
  `cogames_agents.policy.scripted_registry`.
- [Creating Scripted Agents](creating-scripted-agents.md): how to add a new
  Python scripted policy to this package.
- [Scripted Baselines How-To](scripted-baselines-howto.md): common CogsGuard
  scripted-policy run commands and diagnostics.
- [Training and Submission Guide](training-and-submission-guide.md): training,
  evaluation, and tournament submission workflows.
- [Leaderboard Submission Process](leaderboard-submission-process.md): policy
  upload and submit command reference.
- [App Backend Eval Pipeline](app-backend-eval-pipeline.md): how tournament
  evaluation gets `cogames-agents` code.
- [Mettabox Guide](mettaboxes.md) and
  [AWS SSO on Mettabox](aws-sso-on-mettabox.md): GPU box and auth operations.
- [Scripted Agent Implementation README](../src/cogames_agents/policy/scripted_agent/README.md):
  implementation structure for Python scripted policies.
- [CogsGuard Policy README](../src/cogames_agents/policy/scripted_agent/cogsguard/README.md):
  CogsGuard role policy behavior and URI parameters.
- [Benchmark Scripts](../scripts/README.md): local benchmark, report, observer,
  rollout, and parity scripts.
- [Cyborg Framework](../coborg_framework/README.md): reusable two-loop agent
  framework reference.
- [Cyborg Python Quickstart](../coborg_framework/PYTHON_FRAMEWORK.md): short
  framework usage guide.

## Analysis And Historical Notes

The following docs are useful context, but they capture dated experiments,
working notes, or analysis snapshots. They can mention retired policy names such
as `ladybug`, `ladybug_py`, or `planky`; use
[Scripted Agent Registry](scripted-agent-registry.md) for the current names.

- [Aligned Junction Held Investigation](aligned_junction_held_investigation.md)
- [Beta CvC Policy Validation](beta-cvc-policy-validation.md)
- [CoGames Eval Internals](cogames-eval-internals.md)
- [Cogas Agent Design](cogas-agent-design.md)
- [CogsGuard Mechanics Deep Dive](cogsguard-mechanics-deep-dive.md)
- [Eval Results Log](eval-results-log.md)
- [Evolution System Architecture](evolution-system-architecture.md)
- [Machina1 Agent Analysis](machina1-agent-analysis.md)
- [Nim vs Python Agents Comparison](nim-vs-python-agents-comparison.md)
- [Role Distribution Analysis](role-distribution-analysis.md)
- [Role vs Role-Nim Parity Findings](role-vs-role-nim-parity-findings-2026-02-22.md)
- [Tribal Village Temple Role System Notes](0018-tribal-village-temple-roles.md)
- [W&B Analysis for CogsGuard Training](wandb-analysis-cogsguard-training.md)

## Source Of Truth

- Policy names: `cogames_agents.policy.scripted_registry` plus
  `cogames policies`.
- Python scripted policies:
  `src/cogames_agents/policy/scripted_agent/`.
- Nim-backed policies: `src/cogames_agents/policy/nim_agents/`.
- CogsGuard role behavior:
  `src/cogames_agents/policy/scripted_agent/cogsguard/`.
- Reusable Cyborg framework: `src/cogames_agents/cyborg/`.
- Tests: `tests/`.
- Package metadata: `pyproject.toml`.

When docs and code disagree, update the stale source or mark the document as a
historical note instead of layering caveats over incorrect instructions.
