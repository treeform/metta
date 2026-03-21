# Cog Cyborg Runtime For LLM CvC Play

> **Status:** In Review **Author:** Richard + Codex **Created:** 2026-03-20
> **Scope:** `cog-cyborg`, `packages/mettagrid`, `packages/cogames`
> **Supersedes:** the former `0031`, `0032`, and `0033` cyborg-spec stack as the single current-state runtime
> reference for LLM CvC play.

## Summary

`AnthropicCyborgPolicy` is the primary public live-policy surface for the current CvC code-mode work, with
`OpenAICyborgPolicy` as a sibling provider variant that shares the same runtime pattern. The LLM does not choose raw
joystick actions every step. Instead, it writes and revises a small per-cog `main.py`; that code returns a
`MacroDirective`-shaped dict such as miner / aligner / scrambler, target focus, resource bias, and objective; and the
semantic baseline turns that directive into actual movement, mining, deposits, gear pickup, heart handling,
retreating, junction alignment, and scrambling.

This spec replaces the older split between broad SDK planning, salvage planning, and cleanup planning with one current
runtime spec centered on `cog_cyborg`. The near-term work is now concrete: keep the low-level policy running while LLM
reviews happen in the background, make the `Monologue` transcript surface much more legible, and simplify the
packaging and runner boundary so a submission can be "an executable policy bundle or socket-backed player process that
receives observations and returns actions" instead of a pile of repo-specific wiring.

## Problem

Coding agents are the primary target users for this surface, but the current product shape is still too split across
old specs and too tied to the current implementation details.

The current runtime works, but it still has three important problems:

- The main cyborg guidance used to be fragmented across the older `0031` / `0032` / `0033` spec stack, even though
  most of the work those specs proposed had already landed or changed shape.
- The LLM review path is still synchronous. On 2026-03-20, the smoke command
  `uv run cogames play -m machina_1 -c 1 --steps 10000 -r gui --autostart -p 'class=cog_cyborg.policy.AnthropicCyborgPolicy,kw.model=global.anthropic.claude-sonnet-4-5-20250929-v1:0'`
  logged `Action took 17825ms` and `Action took 14482ms`, which matches the current "pause while the model thinks"
  behavior.
- The new transcript panel is useful, but it is still too raw. It shows too much low-level runtime transcript and not
  enough of the high-signal questions a user actually wants answered while watching a cog.

That leaves the system in an awkward middle state:

- the architecture is already per-cog and code-mode
- the public entrypoint is already `AnthropicCyborgPolicy`
- the artifacts are already close to the desired player bundle
- but the runtime still blocks during reviews, the UI is noisy, and the submission boundary is not yet minimal

## Solution

Adopt one `cog_cyborg`-centered runtime spec and treat the current architecture as follows:

1. One primary public live-policy surface for this spec: `AnthropicCyborgPolicy`.
2. One core control split: model-written `main.py` chooses semantic directives, and `SemanticCogAgentPolicy` executes
   them.
3. One per-cog live workspace: `main.py`, `memory.md`, `plan.md`, append-only traces, and isolated agent ids.
4. One runtime review loop: policy logs can trigger LLM work, and the LLM may rewrite `main.py`, `memory.md`, and
   `plan.md`, and the runtime applies those updates safely.
5. One next runtime change: make reviews asynchronous so the semantic baseline keeps stepping while the LLM is busy.
6. One packaging target: a runnable player bundle or socket-backed player process that can be shipped as a submission.

`mettagrid_sdk` still matters because `step(sdk)` targets that surface, but this spec is not an SDK-planning document.
It is the current product spec for getting LLMs, especially coding agents, to play CvC through `cog_cyborg`.

## Goals

- [ ] Keep one committed spec as the primary current-state reference for LLM CvC play.
- [ ] Describe the current public runtime around `AnthropicCyborgPolicy`, `AnthropicPilotSession`, `PilotSession`,
      `LivePolicyBundleSession`, and `SemanticCogAgentPolicy`.
- [ ] Preserve the current per-cog live bundle model: executable `main.py`, editable `memory.md`, editable `plan.md`,
      append-only experience / decision / transcript logs, and isolated cog ids.
- [ ] Make asynchronous review application the next runtime priority so the semantic baseline can keep playing while
      the LLM is thinking.
- [ ] Define how the transcript / monologue surface should become concise, high-signal, and episode-debuggable.
- [ ] Define the runner and packaging boundary for a future submission bundle without folding that work back into the
      SDK spec stack.

## Non-Goals

- Re-planning the full `mettagrid_sdk` semantic surface in this document.
- Returning to every-step raw-action LLM control.
- Replacing the semantic baseline with prompt-only low-level control.
- Moving cognition, eval, or offline analysis ownership back into `cog-cyborg`.
- Designing the full future "skills package" catalog in the same pass as the runtime spec.

## Design

### Public Entry Surface

The public class for this spec is `AnthropicCyborgPolicy`.

There is also a sibling `OpenAICyborgPolicy` entrypoint that reuses the same code-mode runtime shape. This document
focuses on the Anthropic path because that is the current CvC configuration being iterated on.

Its current role is simple and correct:

- create one pilot session per cog
- create one semantic-policy wrapper per cog
- keep per-agent runtime state isolated
- expose stable short names for CLI / URI loading

The important naming decision is already made: the product surface is `cyborg`, not a vague `pilot` or `hybrid`
feature name.

### Layer Cake

The current runtime stack is:

1. `AnthropicCyborgPolicy`
2. `AnthropicPilotAgentPolicy`
3. `AnthropicPilotSession`
4. `PilotSession`
5. `LivePolicyBundleSession`
6. bounded `step(sdk)` execution
7. `SemanticCogAgentPolicy`
8. Cogsguard semantics and simulator behavior below that

In one sentence: the model writes a tiny strategic brain, the semantic baseline executes it as concrete gameplay, and
the runtime owns the live workspace, rewrite loop, artifacts, and transcript.

### What The LLM Actually Controls

The model is not choosing primitive moves. It writes `main.py`, whose required entrypoint is:

```python
def step(sdk):
    ...
    return {
        "role": "miner",
        "objective": "resource_coverage",
        "resource_bias": "silicon",
        "target_entity_id": "extractor@12,7",
        "target_region": "east_lane",
        "note": "keep extractor pinned until hearts online",
    }
```

The directive stays intentionally narrow:

- `role` selects the semantic behavior family
- `objective` selects the strategic phase
- `target_entity_id` pins one exact entity when needed
- `target_region` biases a broader lane or region
- `resource_bias` prefers a resource type but does not hard-lock one extractor
- `note` is short human-readable context

Everything below that remains deterministic runtime or semantic-baseline work.

### Per-Cog Live Workspace

Each cog already maps cleanly to a small live bundle:

- `main.py`
- `memory.md`
- `plan.md`
- `experience_trace.jsonl`
- `decision_log.jsonl`
- `review_transcript.log`
- optional helper files later, if we decide the bundle needs them

The current runtime behavior should stay:

- `main.py` is written as an executable artifact and remains the canonical bundle entrypoint, even though the current
  runtime compiles and executes its source in-process
- `memory.md` is editable short-lived working memory
- `plan.md` is editable durable strategy
- `experience_trace.jsonl` is append-only observations, outputs, and runtime summaries
- `decision_log.jsonl` is append-only review outcomes
- `review_transcript.log` is append-only runtime-to-LLM and LLM-to-runtime transcript
- each cog has isolated files, memory, and trigger history

This is already the right mental model for bundling and submission. The runtime should continue to look like "one cog,
one private workspace".

### Current Review Loop

The current live review loop already has the right shape:

1. if no `main.py` exists, initial generation creates it
2. the runtime executes `step(sdk)` under a bounded sandbox
3. the policy may emit `sdk.log.write(LogRecord(...))`
4. the policy may request review only through `sdk.log.write(..., review=ReviewRequest(...))`
5. the review backend may rewrite `main.py`, `memory.md`, and `plan.md`
6. the runtime stores generation, execution, experience, decision, and transcript artifacts

That part should not be replaced. It is the correct core loop.

The main change is scheduling:

- today, `schedule_runtime_log(...)` only stores one pending runtime review
- `directive_for_state(...)` processes that runtime-telemetry review synchronously under the same lock used for
  execution
- reviews emitted directly from `step(sdk)` via `sdk.log.write(..., review=ReviewRequest(...))` are also processed
  synchronously in the live execution path
- as a result, either review path can stall the environment while the provider call runs

### Immediate Runtime Follow-Up: Async Reviews

The next runtime PR should change review scheduling, not the product shape.

Target behavior:

- a cog keeps running its last accepted `main.py` while a review is in flight
- runtime telemetry and explicit review requests enqueue review work instead of blocking the current step
- accepted rewrites apply atomically between steps
- the runtime records which policy version produced each action and which later review replaced it
- slow providers are acceptable if they only trigger a small number of meaningful rewrites per episode

This means a slow model can still be useful:

- the semantic baseline handles the fast loop
- the LLM handles occasional strategic rewrites
- a long episode may only need on the order of tens of reviews, not thousands

Acceptance for the async change:

- the smoke path no longer logs multi-second action stalls caused by waiting on the review API
- `main.py` rewrites still take effect during the same episode
- artifact files preserve a clear before/after history of those rewrites
- no concurrent partial write can corrupt `main.py`, `memory.md`, or `plan.md`

### Transcript And UI Surface

The transcript path already exists:

- `PilotAgentPolicy` exposes sidecar debug info
- rollout extracts transcript-tail deltas into dialogue updates
- Mettascope renders those deltas in the Monologue panel

What is missing is product shape, not plumbing.

The panel should prioritize:

- current policy generation count and reason
- current objective, role, and target
- the last few high-signal policy logs
- active or recently completed review requests
- a concise review summary and whether `main.py`, `memory.md`, or `plan.md` changed
- a diff-oriented view of `main.py` changes across the episode

The panel should stop defaulting to:

- long raw transcript dumps
- repeated boilerplate prompt content
- full JSON blobs when one short summary would do
- mixing low-level runtime chatter with the one decision that actually mattered

The guiding question is simple: when a user clicks a cog, they should be able to tell what policy is running now,
what changed most recently, why it changed, and what the cog is trying to do.

### Transport And Packaging Boundary

The runtime should converge on a simpler player boundary than "import a bunch of repo internals".

The target contract is:

- the runner launches an executable `main.py` or talks to a socket-backed player process
- the runner sends observations or an equivalent step request
- the player returns a low-level action at the external process boundary
- any `MacroDirective` remains an internal control boundary inside the cyborg runtime, not the runner-facing contract
- the player owns its local memory and append-only logs
- the bundle is self-contained enough to ship as a benchmark submission

The existing WebSocket policy-server path in `mettagrid` is already relevant here. The point is not to invent an
entirely different transport; the point is to make `cog_cyborg` feel like a clean runnable player bundle on top of an
existing transport rather than a one-off in-tree special case.

The packaging direction should stay separate from `mettagrid_sdk`:

- `mettagrid_sdk` defines the semantic interface the policy code targets
- `cog_cyborg` owns the live runtime bundle and provider integration
- future game or mettagrid skill packages can layer on top of that without becoming the runtime itself

### Three Selves

The current system should be thought of as three layers, even if only the first is fully built in-tree today:

1. the locked-down in-episode self that can only act through `step(sdk)`, `memory.md`, `plan.md`, and review logs
2. the between-episode learning self that reads archived traces and updates strategy
3. the more open-ended experimental self that can test variants, write helpers, and decide what should be promoted

This spec is mostly about layer 1. The artifact model is intentionally designed so layers 2 and 3 can exist later
without changing the in-episode control contract.

## Open Questions

1. Should the async review worker be per-cog, per-policy instance, or shared across all cogs in a match?
2. Should the next UI iteration keep the raw transcript as a secondary tab, or replace the current monologue panel
   entirely with a structured event view?
3. What is the minimal submission bundle shape: single executable `main.py`, a small directory with helper files, or a
   socket-backed process image?
4. Which pieces of the future skill library belong in the runtime bundle versus separate `mettagrid` / `cogsguard`
   skill packages?
