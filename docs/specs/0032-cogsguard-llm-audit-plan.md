# Cogsguard LLM Audit And Salvage Plan

> **Status:** In Review **Author:** Richard + Codex **Created:** 2026-03-15

## Summary

Create one reviewable plan for the next Cogsguard LLM / cyborg iteration by combining Lucas Schiavini's archived
Softmax review note, his older `lschiavini/llm-policy` branch/PR, and the current `mettagrid-sdk` / `cog-cyborg`
branches. The outcome is a concrete roadmap for what to salvage next: SDK-owned semantic surfaces, progress and
scenario APIs, deterministic navigation helpers, and benchmark coverage that can tell us when the policy actually got
better at the game.

A searchable text archive of Lucas's write-up lives at `docs/ai/lucas/softmax-review-llm-policy.md`.

## Problem

The useful ideas from the first Cogsguard LLM push are split across too many places:

- Lucas's March 14, 2026 write-up captures the key lessons, but not as committed repo guidance.
- The older `lschiavini/llm-policy` branch/PR `#4090` contains deterministic tools, benchmark scripts, and rollout
  logging ideas, but we are treating it as archival context rather than an active implementation target.
- Current `main` already has better foundations than the original branch:
  - `mettagrid-sdk` owns semantic state, prompt adapters, and LLM-facing helpers.
  - `cog-cyborg` owns the bounded code-mode runtime, semantic eval harness, and trajectory analyzer.
- Some of the highest-value follow-ons are still only present in newer closed/open branches rather than on `main`:
  - `#9303` / `relh/sdk-runtime-connection-cleanup`: `CogsguardSemanticSurface`
  - `#9301` / `relh/mettagrid-sdk-scenario-presets`: a Cogsguard progress surface, scenario presets, learnings, and
    the narrower objective-aware progress probes first explored in `#9282`

That leaves us with duplicated logic and missing evaluation coverage:

- `AnthropicPilotSession` still hand-builds shared objectives and progress heuristics instead of consuming an
  SDK-owned progress surface.
- The semantic eval harness on `main` is useful but still small and mostly scenario/probe-based.
- There is no committed benchmark path that reproduces Lucas's most useful questions:
  - did the policy complete the objective more often?
  - how many LLM calls did it need?
  - how many tokens did it spend?
  - did multi-action / subtasks / tools actually improve play?

## Solution

Use the current semantic SDK/runtime split as the base architecture, then salvage only the ideas that still fit that
architecture cleanly:

1. Centralize Cogsguard semantic wiring in `mettagrid-sdk`.
2. Move objective progress, scenario presets, and learned tactical notes into SDK-owned surfaces.
3. Port the deterministic parts of Lucas's tooling into the SDK as helpers or semantic surfaces, not as a revival of
   the old `llm-agent` package.
4. Add a committed benchmark/eval suite that combines short synthetic scenarios with fixed rollout benchmarks and
   token/call accounting.

## Goals

- [x] Archive Lucas's write-up in-repo, record provenance, and preserve the main experimental lessons in a durable
      spec.
- [ ] Distinguish clearly between ideas already on `main`, ideas worth salvaging from newer branches, and ideas that
      should stay dead.
- [ ] Make `mettagrid-sdk` the owner of the Cogsguard semantic surface used by `semantic_cog`, `anthropic_pilot`, and
      trajectory analysis.
- [ ] Add SDK-owned progress and scenario surfaces that can be consumed by runtimes, evals, and prompt/reference
      rendering without duplicating heuristics.
- [ ] Define a benchmark plan that can answer both gameplay-quality and cost questions for future LLM policy changes.

## Non-Goals

- Reviving `packages/llm-agent` as a direct dependency or restoring its full prompt-heavy architecture.
- Reintroducing every-step natural-language control loops as the primary path.
- Copying Lucas's tool-call JSON protocol unchanged into the current code-mode runtime.
- Locking down final benchmark thresholds in this spec before the first committed benchmark harness exists.

## Design

### Audit Summary

Lucas's write-up reports one clear result: across 288 trials, subtasks with tool-calling delivered about a 60% token
reduction versus single-action control. The archived note now lives as searchable text in
`docs/ai/lucas/softmax-review-llm-policy.md`, including the specific claims this spec depends on and the full
write-up content. It also describes the main progression:

- single action
- multi action
- subtasks
- subtasks plus tool-calling (`navigate_to`)

The key lessons still worth carrying forward are:

- every-step LLM control costs too much
- deterministic helpers matter
- shorter benchmarks can hide long-run token and memory failures
- scenario-style evals are needed so "better prompts" does not become the only success metric

### What `main` Already Has

The current codebase already absorbed some of the right ideas:

- `mettagrid-sdk`
  - compact helper queries plus SDK-owned Cogsguard prompt/reference rendering
- `cog-cyborg` today, with pending relocation of some eval/analysis pieces into `cog-cognition` via `#9319` /
  `#9322`
  - synthetic scenario/probe evals against the real semantic policy
  - offline trajectory analysis for live semantic policies
  - bounded `step(sdk)` execution

That means the repo should continue on the semantic SDK + code-mode runtime path, not revert to the old monolithic
`llm-agent` package.

### Workstream 1: Land One SDK-Owned Cogsguard Semantic Surface

Salvage `#9303` and make one SDK-owned `CogsguardSemanticSurface` the canonical boundary for:

- state building
- event extraction
- prompt rendering
- SDK construction with shared objectives

This should replace repeated hand-wiring in:

- `cog_cyborg.policy.semantic_cog`
- `cog_cyborg.policy.anthropic_pilot`
- `cog_cyborg.analysis.trajectory`

This is mostly a cleanup/simplification step, but it matters because it shrinks the number of Cogsguard-specific
contracts that future LLM work has to keep aligned.

### Workstream 2: Add Cogsguard-Owned Progress, Scenarios, And Learnings

Salvage `#9301` and move the opening/progress logic out of the Anthropic pilot into a Cogsguard-owned SDK surface
first:

- add a Cogsguard progress snapshot/surface rather than promoting a generic `sdk.progress` contract immediately
- add `CogsguardProgressTracker`
- add `CogsguardScenarioBuilder` and `CogsguardScenarioPresets`
- add `CogsguardLearning` / `render_cogsguard_learnings(...)`

Why this is the next highest-value step:

- `AnthropicPilotSession` currently computes seen/missing resources and stagnation signals itself.
- those signals are also the right basis for prompt context, benchmark metadata, and eval assertions.
- Lucas's write-up explicitly calls out that he needed better benchmark objectives and summary logs to tell whether the
  policy improved.
- `#9301` already supersedes the narrower standalone progress-probe branch, so follow-on work should treat it as the
  canonical progress/scenario target.

Short-term use sites:

- `render_sdk_reference(...)` should show progress and selected learnings.
- `AnthropicPilotSession` should consume the SDK progress snapshot rather than hand-rolling the same logic.
- scenario presets should seed the semantic eval harness so we stop duplicating ad hoc `_build_state(...)` helpers in
  tests.

### Workstream 3: Salvage Deterministic Navigation And World-Model Helpers

The most interesting surviving idea from `#4090` is not the old package shape. It is the deterministic tooling:

- `navigate_to(...)`
- BFS movement toward an adjacent interaction tile
- persistent spatial memory and optimistic pathfinding over explored space

We should not port the old tool API verbatim. The current runtime is code-mode and returns `MacroDirective`s, not the
older action/subtask JSON protocol. The likely salvage path is:

- extend `KnownWorldState` and/or helper catalog support for navigation-friendly world knowledge
- add deterministic helper queries that expose route or reachability facts to `step(sdk)` code
- keep the policy focused on choosing targets and phases, while deterministic movement/pathing stays below it

Candidate helper shapes to investigate:

- `sdk.helpers.nearest_known_entity(...)`
- `sdk.helpers.path_length_to_position(position)`
- `sdk.helpers.reachable_frontier_regions()`
- `sdk.helpers.route_to_adjacent_position(position)`

The constraint is important: the SDK should expose reusable deterministic facts, not force the policy back into
micromanaging raw moves.

### Workstream 4: Commit A Real Benchmark Suite

Lucas's branch had the right benchmark questions even though the package shape was too large:

- fixed 200-step objective runs
- sequential vs unordered extractor objectives
- single vs multi vs subtask mode comparisons
- token / call accounting
- JSONL result files with analysis scripts

The current repo should reintroduce those ideas through the current packages:

- `mettagrid-sdk`
  - scenario presets and benchmark fixtures
- `cog-cyborg`
  - benchmark harnesses against the semantic baseline and live code-mode policy
- optional `cogames` or top-level tooling
  - CLI entrypoints for rollout benchmarks and report generation

The first benchmark slice should be small and durable. To avoid benchmark drift, `cog-cyborg` should own a committed
benchmark manifest that freezes the initial mission config, 200-step budget, and fixed seed sweep for the first rollout
comparison:

- synthetic scenario assertions using committed presets
- a fixed rollout benchmark with a single extractor-style mission, a 200-step budget, and a committed seed sweep
- recorded metrics:
  - objective success / partial completion
  - steps
  - LLM calls
  - input tokens
  - output tokens
  - trigger/rewrite counts

This gives us one place to compare prompt/runtime changes without relying on anecdotes or long manual log reviews.

### Recommended Implementation Order

1. Land `CogsguardSemanticSurface` from `#9303`.
2. Land the Cogsguard progress surface, scenario presets, and learnings from `#9301`.
3. Refactor existing eval tests to consume scenario builders/presets.
4. Add a first committed rollout benchmark harness and JSONL report schema.
5. Prototype deterministic navigation/world-model helpers on top of the new SDK surfaces.

This order keeps the benchmark work anchored to stable SDK contracts instead of building another one-off evaluation
stack.

## Open Questions

1. Should route/pathfinding support live as helper methods on `MettagridHelpers`, as a game-specific `sdk.navigation`
   surface, or as richer `known_world` state only?
2. Where should the first committed rollout benchmark entrypoint live: `cog-cyborg`, `cogames`, or a top-level tool?
3. How much of Lucas's old objective suite should become canonical benchmarks versus one-off exploratory scripts?
4. What bar should the Cogsguard-owned progress surface clear before we promote any of it into a generic SDK-wide
   contract?
