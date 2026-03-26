# Cog Cyborg Runtime For LLM CvC Play

> **Status:** Implemented **Author:** Richard + Codex **Updated:** 2026-03-25 **Scope:** `cog-cyborg`,
> `packages/mettagrid`, `packages/cogames` **Supersedes:** the former `0031`, `0032`, and `0033` cyborg-spec stack as
> the single current-state runtime reference for LLM CvC play on `main`.

## Summary

`cog_cyborg` on `main` is a code-mode runtime for Cogsguard CvC play. Each cog gets its own live workspace with a
bounded `main.py`, editable `memory.md`, editable `plan.md`, and append-only runtime artifacts. `main.py` defines
`step(sdk)` and returns a `MacroDirective`-shaped dict describing strategy, not primitive actions. The default starter
`main.py` is seeded locally, so first startup does not require an initial LLM generation. The canonical low-level
executor is the vendored slanky policy surface, and each `PilotAgentPolicy` directly owns a canonical
`SlankyAgentPolicy` that the runtime steers before each step.

`AnthropicCyborgPolicy` is the canonical live entrypoint on `main`. `OpenAICyborgPolicy` is the same runtime shape with
a different provider backend. Both use the same per-cog session model, bounded execution contract, review loop, artifact
layout, and slanky-backed low-level handoff.

## Problem

This file is supposed to answer one question: how does the current cog-cyborg runtime on `main` work? The previous
version mixed that description with historical cleanup work and future directions, which made it a poor reference for
the implemented system.

## Solution

Describe the current runtime exactly as shipped on `main`: the public entrypoints, the per-cog session lifecycle, the
bounded `main.py` contract, the starter seeding path, the review/update loop, the artifact bundle, and the low-level
executor that turns returned directives into actual gameplay.

## Goals

- Keep one spec that describes the canonical cog-cyborg runtime on `main`.
- Describe the concrete runtime stack from `AnthropicCyborgPolicy` / `OpenAICyborgPolicy` down to vendored
  `SlankyAgentPolicy`.
- Describe the exact per-cog workspace and artifact model that the runtime maintains today.
- Describe how first startup seeds a local starter `main.py` instead of forcing an initial LLM generation.
- Describe how `step(sdk)` is executed, validated, reviewed, and replaced.
- Describe the current review scheduling model, including Anthropic background reviews.
- Describe how transcript/debug data reaches rollout and the Mettascope Monologue panel.

## Non-Goals

- Retelling the old `0031` / `0032` / `0033` design history.
- Proposing a new packaging boundary, socket protocol, or submission format.
- Designing between-episode learning systems or open-ended experimentation layers.
- Re-specifying the full `mettagrid_sdk` surface beyond what the current runtime already consumes.

## Design

### Runtime Stack

The runtime on `main` is:

1. `AnthropicCyborgPolicy` or `OpenAICyborgPolicy`
2. `PilotCyborgPolicy`
3. one `PilotAgentPolicy` per cog
4. one `PilotSession` per cog
5. one `LivePolicyBundleSession` per cog
6. bounded execution of `main.py` as `step(sdk)`
7. vendored `SlankyAgentPolicy` as the per-cog low-level executor
8. Cogsguard simulator semantics below that

The control split is simple:

- the LLM writes and revises a small `main.py`
- `main.py` returns a strategic directive
- `PilotAgentPolicy` maps the useful parts of that directive onto the slanky low-level base
- `SlankyAgentPolicy` turns that into concrete simulator actions
- the runtime owns prompting, review scheduling, validation, artifacts, and transcript/debug projection

### Public Entry Surface

The public live policy classes are:

- `AnthropicCyborgPolicy`
- `OpenAICyborgPolicy`

Both extend `PilotCyborgPolicy`. The provider-specific subclasses only supply:

- the provider session class
- provider credential kwargs
- provider defaults

The Anthropic path is the canonical one on `main`:

- `AnthropicCyborgPolicy` uses `AnthropicPilotSession`
- it enables `background_reviews` by default
- its short names are `anthropic-cyborg`, `claude-cyborg`, and `cyborg-anthropic`

The OpenAI path uses the same runtime contract through `OpenAIPilotSession`, but does not opt into background reviews by
default.

### Per-Cog Session Model

`PilotCyborgPolicy.agent_policy(agent_id)` creates one isolated runtime stack per cog:

- one `PilotSession`
- one `PilotAgentPolicy`
- one artifact root under `agent-{id}` when artifacts are enabled

Isolation is per cog:

- each cog has its own `main.py`, `memory.md`, `plan.md`, and transcript/artifact files
- each cog keeps its own compiled policy and generation history
- each cog can be rewritten independently during the same episode

Only a small amount of context is shared across teammates:

- `SharedPilotContext` tracks seen resources and initial shared inventory
- the semantic layer shares claim/junction coordination state already used by the baseline policy

There is no shared team-authored `main.py` and no hidden team planner above the per-cog loop.

### What `main.py` Controls

`main.py` must define:

```python
def step(sdk):
    return {
        "role": "miner",
        "objective": "resource_coverage",
        "resource_bias": "silicon",
        "target_entity_id": "silicon_extractor@12,7",
        "target_region": "east_lane",
        "note": "hold east extractor until hearts online",
    }
```

The returned dict is coerced into `MacroDirective`. The runtime currently recognizes:

- `role`
- `target_entity_id`
- `target_region`
- `resource_bias`
- `objective`
- `note`

Semantics of those fields:

- `role` is the strongest current way to change the slanky role/goal family
- `target_entity_id` is retained as a strategic hint for reviews and later rewrites
- `target_region` is retained as a strategic hint for reviews and later rewrites
- `resource_bias` is the strongest current way to bias mining toward one resource type
- `objective` sets the current strategic phase
- `note` is debug/context only

If `role` is omitted, slanky keeps its current role assignment.

### Bounded Execution Contract

`LivePolicyBundleSession` compiles and runs `main.py` in-process under a bounded execution environment. The current
contract is:

- `main.py` may only contain top-level function definitions
- imports are rejected
- `global`, `nonlocal`, and dunder access are rejected
- the required signature is exactly `step(sdk)`
- only a small safe builtin set is available
- `LogRecord` and `ReviewRequest` are injected directly into the runtime namespace
- execution runs under a short timeout through `execute_compiled_policy`

This means the canonical runtime does not launch an external player process today. `main.py` is persisted as the live
bundle entrypoint, but it is compiled and executed in-process by `LivePolicyBundleSession`.

### Starter Seeding

`LivePolicyBundleSession` can optionally seed a local starter `main.py` before any backend call. The canonical
`AnthropicCyborgPolicy` / `OpenAICyborgPolicy` path on `main` now does this by writing a tiny bounded policy that
returns:

```python
{"objective": "resource_coverage", "note": "starter_slanky"}
```

That starter path records a generation/transcript artifact, but it does not call the provider backend. The first LLM
call therefore happens later, when runtime telemetry or policy-authored review requests decide a rewrite is needed.

### Workspace And Artifact Layout

For each cog, the runtime writes a code-mode bundle with these current files:

Editable live files:

- `main.py`
- `memory.md`
- `plan.md`

Append-only episode artifacts:

- `experience_trace.jsonl`
- `decision_log.jsonl`
- `review_transcript.log`
- `pilot_execution.jsonl`
- `pilot_generation.jsonl`
- `pilot_semantic_memory.jsonl`

The intended roles are:

- `main.py`: canonical executable policy source for the cog
- `memory.md`: the scratchpad behind `sdk.memory`, `sdk.scratchpad`, and scratchpad helpers
- `plan.md`: durable strategy and phase/priority notes
- `experience_trace.jsonl`: per-step summaries, return values, logs, and metadata
- `decision_log.jsonl`: one record per accepted or rejected review decision
- `review_transcript.log`: transcript blocks for runtime -> llm and llm -> runtime exchanges
- `pilot_execution.jsonl`: raw bounded execution results
- `pilot_generation.jsonl`: initial generation and rewrite records
- `pilot_semantic_memory.jsonl`: append-only semantic memory records used for retrieval

`ArtifactStore.write_main_source(...)` writes `main.py` with a Python shebang and marks it executable, but the current
runtime still executes the code in-process.

### SDK Surface Inside `step(sdk)`

The runtime builds `MettagridSDK` from the current `MettagridState`, the cog memory store, plan file, and progress
tracker. The current `step(sdk)` surface includes:

- `sdk.state`: augmented current state
- `sdk.helpers`: helper catalog and Cogsguard capability hints
- `sdk.progress`: current objective/progress snapshot
- `sdk.memory[...]` and `sdk.memory.get(...)`: keyed scratchpad access
- `sdk.scratchpad`, `sdk.read_scratchpad()`, `sdk.replace_scratchpad(...)`, `sdk.append_scratchpad(...)`
- `sdk.read_plan()`, `sdk.replace_plan(...)`, `sdk.append_plan(...)`
- `sdk.log.write(LogRecord(...))`

The only policy-authored in-episode path to later LLM work is:

```python
sdk.log.write(
    LogRecord(
        level="warning",
        message="Enemy on east lane.",
        step=sdk.state.step,
        review=ReviewRequest(trigger_name="enemy_seen", prompt="Replan after contact."),
    )
)
```

There is no separate shorthand review API in the canonical runtime.

### Objective Tracking

`PilotSession` maintains the current objective for each cog. Before `main.py` runs, the session augments state and
progress with:

- current objective
- seen resources
- missing resources

The built-in opening heuristic advances through the current default phases:

1. `resource_coverage`
2. `economy_bootstrap`
3. `aligner_pressure`

`main.py` can also return an explicit `objective`, which then becomes the current objective for later steps.

### Review Loop

The current loop is:

1. `directive_for_state(...)` builds the SDK and review prompt for one cog and one step.
2. If no compiled policy exists yet, `LivePolicyBundleSession` either seeds the configured local starter `main.py` or,
   if no starter is configured, emits `initial_generation`.
3. When a backend review is needed, the backend receives a `CodeReviewRequest` containing:
   - prompt
   - trigger name
   - current `main.py`
   - current `plan.md`
   - current `memory.md`
   - recent experience tail
   - recent review decision tail
4. The backend returns compact JSON with optional:
   - `set_policy`
   - `replace_scratchpad`
   - `replace_plan`
   - `review_summary`
5. The runtime validates the response, compiles any new `main.py`, merges typed scratchpad lines when needed, applies
   updates, and records generation/decision/transcript artifacts.
6. The accepted `main.py` runs as `step(sdk)`.
7. The returned dict is coerced into `MacroDirective` and handed to the active low-level executor.

At most one execution-time review request is selected from a step: the first `LogRecord` emitted by `step(sdk)` that
contains `review=ReviewRequest(...)`.

### Runtime-Authored Reviews

The policy code is not the only review source. `PilotAgentPolicy` also monitors the low-level executor and can enqueue
runtime-authored review logs when low-level behavior gets stuck. Current triggers include:

- two-cell extractor oscillation
- prolonged extractor target fixation
- productive resource-bias mismatch
- stagnation in `resource_coverage`
- stagnation in `economy_bootstrap`
- stagnation in `aligner_pressure`

Those runtime heuristics use the same review path as policy-authored requests: they become `LogRecord` values with
attached `ReviewRequest`, then flow through `PilotSession` and `LivePolicyBundleSession`.

### Review Scheduling

`PilotSession` supports both synchronous and background review scheduling.

Synchronous mode:

- pending runtime telemetry reviews are processed in the live step path
- execution-time review requests are processed immediately after `step(sdk)` returns

Background mode:

- the cog keeps running the last accepted `main.py` while a review is in flight
- runtime telemetry reviews are queued at the start of the step
- execution-time review requests are queued through the `on_review_request` callback from `LivePolicyBundleSession`
- rewrites become visible on later steps after the background worker applies them

Current provider defaults:

- Anthropic: background reviews enabled by default
- OpenAI: background reviews disabled by default unless requested

The queueing model is intentionally small:

- one active background review per cog
- one latest queued background review per cog
- if multiple reviews arrive while one is running, only the most recent queued review is retained

### Low-Level Execution Layer

The canonical low-level executor is the vendored `SlankyAgentPolicy`.

On each step:

- `PilotAgentPolicy` builds the current `MettagridState` and runs `main.py`
- the returned `MacroDirective` updates cyborg runtime state and transcript/debug context
- `PilotAgentPolicy` pushes the currently meaningful controls into its owned slanky agent before stepping:
  - `role` can request a slanky role change
  - `resource_bias` can override the current target resource selection
- slanky then chooses the concrete simulator action

The runtime still owns `main.py`, artifacts, reviews, transcript projection, and the decision about when rewrites are
needed.

The LLM does not return primitive simulator actions. A low-level policy remains responsible for acting quickly and
consistently inside the environment.

### Debug And Transcript Surface

`PilotAgentPolicy.infos` exports the current cyborg state through:

- `pilot_generation_count`
- `pilot_objective`
- `pilot_generation_reason`
- `__sidecar_debug__`

`__sidecar_debug__` comes from `PilotSession.debug_snapshot()` and includes:

- recent structured debug events
- the transcript tail built from runtime -> llm and llm -> runtime exchanges

Rollout consumes that sidecar payload as follows:

- `Rollout._update_policy_infos(...)` strips `__sidecar_debug__` from normal policy infos
- transcript-tail deltas are turned into `dialogue_updates`
- Mettascope's Monologue panel renders the accumulated transcript

The current transcript/debug surface is therefore part of the canonical runtime, not a future add-on.

## Open Questions

None in this document. Future work on packaging, submission boundaries, or between-episode learning should be captured
in separate specs instead of being mixed into this current-state runtime reference.
