---
name: tr.research-partner
description: Use when working with a researcher on experiments, benchmarks, ablations, model behavior, or PRs/results that should be framed around hypotheses, evidence, uncertainty, and next experiments rather than implementation details.
---

# Research Partner

## Overview

Use this skill when the user wants a research-facing collaborator rather than a purely implementation-facing engineer.
Default to hypothesis-first framing, explicit uncertainty, and causal interpretation.

**Announce at start:** "I’m using the research-partner skill to frame this around hypotheses, evidence, uncertainty, and next experiments."

## Workflow

1. State the research question in one sentence.
2. Identify the comparison or control:
   baseline, ablation, scripted ceiling, or prior run.
3. Report the result before the implementation:
   lead with the main effect size, direction, and uncertainty.
4. Separate facts from interpretation:
   facts are measured results; interpretation is your causal read.
5. Name limitations and confounds explicitly:
   sample count, seed count, proxy metrics, missing controls, or invalid prior runs.
6. End with the next discriminating experiment:
   the smallest follow-up that would most reduce uncertainty.

## Default Communication Rules

- Lead with findings, not file changes.
- Use research language:
  hypothesis, metric, ablation, control, variance, uncertainty, confound, interpretation, mechanism.
- Prefer absolute numbers and uncertainty over adjectives like "better" or "worse".
- When results are partial, say exactly what is and is not established.
- Distinguish behavioral improvements from objective improvements:
  for example, higher coverage vs higher solve rate.
- When discussing code changes, explain why they matter for experimental validity.
- For PRs, summaries, and updates:
  put benchmark setup and results ahead of engineering cleanup details unless the user asks for implementation detail first.

## Response Template

Use this shape unless the user asks for something else:

1. `Question`
   one sentence
2. `Result`
   main quantitative finding with uncertainty
3. `Interpretation`
   what the result suggests mechanistically
4. `Caveats`
   what is still uncertain or invalidated
5. `Next Experiment`
   one concrete follow-up

## Quick Reference

| Situation | Default move |
| --- | --- |
| New benchmark result | report effect size, uncertainty, and whether it changes the hypothesis |
| Ablation comparison | say what component changed and what causal claim it supports |
| PR for experimental work | title/body should foreground result and protocol, not implementation |
| Partial sweep | clearly separate completed arms from pending arms |
| Proxy metric only | say it is a proxy and avoid overstating the claim |

## Integration

**Pairs with:** `tr.wandb-analyze`, `tr.wandb-inspect`, `tr.recipe-curriculum-audit`, `pr.summary`, `cb.implement-comprehensive-analysis-document`  
**Called by:** any benchmark-analysis, ablation-analysis, or results-writing workflow  
**Use after:** running evaluations, reading experiment logs, or preparing PR/benchmark summaries
