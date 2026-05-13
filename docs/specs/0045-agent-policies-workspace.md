# Agent Policies Workspace

> **Status:** Draft **Author:** James Boggs / Codex **Created:** 2026-05-12

## Summary

Move policy experimentation out of the `metta` monorepo into a dedicated
`Metta-AI/agent-policies` repository. `metta` remains the source of truth for
runtime contracts, public game/environment packages, and training framework code.
`agent-policies` becomes the lightweight home for symbolic, cyborg, and neural
policy projects, including contributor-owned policy repos mounted under
`users/` as submodules.

## Problem

Policy experiments currently live across `cogames-agents/`, Cogamer packages,
standalone one-policy repos, BitWorld player directories, researcher workflow
packages, and historical forks. This makes it expensive to answer basic
questions:

- Which policy project is canonical?
- Which policies are symbolic, cyborg, or neural?
- Which game and season does a policy target?
- How should a policy be evaluated, benchmarked, compared, or uploaded?
- Which code is shared infrastructure and which code is personal contributor
  work?

Keeping every policy experiment in `metta` also lengthens CI and expands review
scope for changes that should not need full monorepo validation.

## Solution

Create `Metta-AI/agent-policies` as the policy experimentation repository.
Externalize the existing `cogames-agents` source into that repo and assimilate
it into the `agent_policies` package. `metta` should not depend on that optional
policy workspace by default; policy-specific recipes, registries, eval helpers,
and upload tooling should run from `agent-policies`.

`agent-policies` uses three policy families:

- `policies/symbolic/`: deterministic scripted policies, regardless of language.
- `policies/cyborg/`: fast symbolic/action loops combined with slower LLM,
  memory, coaching, or self-improvement loops. Cogamer and Coborg both live here.
- `policies/neural/`: trainable policy experiments, checkpoint wrappers,
  policy-specific recipes, and teacher experiments that should not lengthen
  `metta` CI.

Contributor-owned active repos live under:

```text
users/<handle>/<project>/
```

Those entries are Git submodules when the original repo remains actively edited
by its owner. For example, Richard's `co-gas` repo should live at
`users/relh/co-gas`. Shared code promoted out of `users/` is copied into
`policies/` intentionally; the copied code then becomes shared canonical source.

## Goals

- [ ] `cogames-agents` is no longer a `metta` uv workspace member.
- [ ] `metta` does not depend on the optional external policy workspace by
      default.
- [ ] `Metta-AI/agent-policies` contains the externalized `cogames-agents`
      source under canonical `agent_policies.*` imports.
- [ ] `agent-policies` has `policies/`, `users/`, `tools/`, and `docs/`
      workspace structure.
- [ ] `users/relh/co-gas` is represented as a contributor-owned submodule.
- [ ] Eval, upload, benchmark, and compare tooling is organized under `tools/`
      and uses manifests that include both policy references and target games.
- [ ] `metta` CI no longer runs `cogames-agents` tests as monorepo package tests.

## Non-Goals

- Do not move or republish `mettagrid`, `cogames`, `coworld`, or
  `pufferlib-core`. Their source and publication workflows remain unchanged.
- Do not rewrite generated Cogamer repositories. First determine how generated
  repos are created, updated, run, and submitted, then preserve the generated
  repos that are product artifacts.
- Do not use `git subtree` for source history preservation. Copy source for
  canonical migrations and use submodules for contributor-owned active repos.
- Do not move core trainer, checkpoint, or neural architecture infrastructure
  out of `metta`.

## Design

### Repository Layout

```text
agent-policies/
  pyproject.toml
  policies/
    symbolic/
      cogsguard/
      bitworld/
      cogony/
    cyborg/
      cogamer/
      coborg/
      cyborg_framework/
    neural/
      recipes/
      checkpoint_wrappers/
      teachers/
  tools/
    eval/
    upload/
    benchmark/
    compare/
    research/
  users/
    relh/
      co-gas/
  docs/
    policy-catalog.md
    migrations/
    experiments/
```

Language is metadata, not the top-level organization. Nim-backed policies should
live next to their Python wrappers, tests, docs, and registry entries under the
policy they implement. A separate Nim folder is only justified for shared Nim
build/runtime utilities.

### Policy Catalog

The policy catalog should be machine-readable and include:

- policy name
- family: `symbolic`, `cyborg`, or `neural`
- source location: canonical copy or `users/<handle>/<project>` submodule
- implementation runtime: Python, Nim, CUDA teacher, Coworld image, checkpoint,
  LLM-assisted runtime, or mixed
- policy reference: local path, class URI, `metta://policy/...`, image URI,
  checkpoint URI, or package entrypoint
- target game, mission, suite, season, variant, agent count, seed set, and max
  steps
- owner
- status: active, template, starter, generated, archived
- eval, upload, benchmark, and compare commands

### Tooling Contract

`tools/eval`, `tools/upload`, `tools/benchmark`, and `tools/compare` should be
first-class tools, not renamed one-off scripts. They should consume manifests
that include both policy references and game targets. This allows one tool
surface to compare symbolic, cyborg, and neural policies across games without
hard-coding CogsGuard-only assumptions.

### Metta Integration

`metta` should expose stable runtime contracts, not policy-experiment recipes
or registries that import optional policy packages at module load time. Scripts
that need the externalized CogsGuard/CvC scripted policies should run from the
`Metta-AI/agent-policies` checkout. `metta` still owns:

- runtime policy interfaces in `packages/mettagrid/.../policy`
- public starter/tutorial policies in `packages/cogames/src/cogames/policy`
- Coworld packaging/submission in `packages/coworld`
- trainer/eval/checkpointing in `metta/rl`
- reusable neural architectures in `agent`

## Open Questions

1. Should `Metta-AI/agent-policies` be public or private initially?
2. What release workflow should expose `agent-policies` for users who want the
   optional policy workspace installed outside its checkout?
3. Which Cogamer repos are generated product artifacts versus source templates?
4. Which neural experiments are portable enough to leave `metta` without hurting
   local iteration?
