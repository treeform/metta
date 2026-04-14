---
name: tr.research-timeline-doc
description:
  Use when writing or updating RL research docs that should preserve experiment history as a dated sequence of
  hypotheses, equations, exact changes, results, caveats, and next experiments.
---

# Research Timeline Doc

## Overview

Use this skill to turn research work into a durable timeline that future agents can reason from. The core rule is:
append dated math-and-evidence entries, do not leave results only in PR bodies or chat history.

**Announce at start:** "I’m using `tr.research-timeline-doc` to write this as a dated research timeline with equations,
evidence, caveats, and next experiments."

## Process

1. Gather sources:
   - current docs in the research folder
   - relevant PR bodies and comments
   - run IDs, W&B summaries, checkpoint/eval outputs, or local result tables
2. Start from the initial approach:
   - describe the architecture and objective before improvements
   - include text equations for representations, losses, and rewards
   - name the intended mechanism and known failure mode
3. Append each improvement as a dated entry:
   - `YYYY-MM-DD - <Research Step>: <Approach Name>`
   - Source: PR, branch, run IDs
   - Exact change: objective before and after, tensors changed, losses changed
   - Equations: text equations, no LaTeX required
   - Protocol: task, seeds, steps, eval count, checkpoint selection, uncertainty
   - Results: table plus effect size against the right baseline
   - Interpretation: mechanism supported or rejected
   - Caveats: confounds, missing controls, proxy metrics
   - Decision: promote, reject, rerun, or ablate
   - Next experiment: the smallest run that reduces uncertainty
4. Keep the current best approach visible:
   - either as the latest timeline entry or a short "current state" section after the timeline
   - say exactly what is established and not established
5. Update the PR body:
   - summarize the new timeline entry
   - link the durable doc
   - do not make the PR body the only place with results

## Quick Reference

| Need                  | Default Move                                                            |
| --------------------- | ----------------------------------------------------------------------- |
| New result            | Append a dated entry with protocol, table, interpretation, and decision |
| New objective         | Show objective before and after with text equations                     |
| Ambiguous improvement | State the comparison that makes the causal claim meaningful             |
| Proxy metric          | Say it is behavioral evidence, not task-solve evidence                  |
| Future direction      | End with the smallest discriminating experiment                         |

## Integration

**Uses:** `tr.research-partner`, `tr.wandb-analyze`, `tr.wandb-inspect`

**Pairs with:** `cf.bop-it`, `cb.implement-comprehensive-analysis-document`
