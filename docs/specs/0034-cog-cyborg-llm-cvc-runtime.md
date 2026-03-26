# Cog Cyborg Runtime For LLM CvC Play

> **Status:** Implemented **Author:** Richard + Codex **Updated:** 2026-03-25 **Scope:** `cog-cyborg`,
> `packages/mettagrid`, `packages/cogames` **Supersedes:** the former `0031`, `0032`, and `0033` cyborg-spec stack as
> the single current-state runtime reference for LLM CvC play on `main`.

## Summary

`cog_cyborg` on `main` is a code-mode runtime for Cogsguard CvC play. Each cog gets its own live workspace with a
bounded `main.py`, editable `memory.md`, editable `plan.md`, and append-only runtime artifacts. `main.py` defines
`step(sdk)` and returns a `MacroDirective`-shaped dict describing strategy, not primitive actions. The default starter
`main.py` is now seeded locally and delegates low-level control to the vendored slanky policy, so first startup does
not require an initial LLM generation. Later rewrites can keep that delegate or hand control back to the semantic
baseline, which handles movement, mining, deposits, gear pickup, retreating, heart handling, junction alignment, and
scrambling.

`AnthropicCyborgPolicy` is the canonical live entrypoint on `main`. `OpenAICyborgPolicy` is the same runtime shape with
a different provider backend. Both use the same per-cog session model, bounded execution contract, review loop, artifact
layout, and semantic handoff.

## Problem

This file is supposed to answer one question: how does the current cog-cyborg runtime on `main` work? The previous
version mixed that description with historical cleanup work and future directions, which made it a poor reference for
the implemented system.

## Solution

Describe the current runtime exactly as shipped on `main`: the public entrypoints, the per-cog session lifecycle, the
bounded `main.py` contract, the starter seeding path, the review/update loop, the artifact bundle, and the low-level
executors that turn returned directives into actual gameplay.

## Goals

- Keep one spec that describes the canonical cog-cyborg runtime on `main`.
- Describe the concrete runtime stack from `AnthropicCyborgPolicy` / `OpenAICyborgPolicy` down to
  `SemanticCogAgentPolicy`.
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
7. default low-level delegation to vendored `SlankyPolicy` when `metadata.delegate_policy == "slanky"`
8. otherwise `SemanticCogAgentPolicy`
9. Cogsguard simulator semantics below that

The control split is simple:

- the LLM writes and revises a small `main.py`
- `main.py` returns a semantic directive, optionally with `metadata.delegate_policy`
- the default starter directive keeps vendored slanky in control
- otherwise `SemanticCogAgentPolicy` turns that directive into concrete simulator actions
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
- `metadata.delegate_policy`

Semantics of those fields:

- `role` selects the semantic behavior family such as miner, aligner, or scrambler
- `target_entity_id` is the strongest control primitive and pins one exact known entity
- `target_region` biases a broader lane or region when one exact target should not be pinned yet
- `resource_bias` is a resource preference over viable extractors, not a hard lock
- `objective` sets the current strategic phase
- `note` is debug/context only
- `metadata.delegate_policy == "slanky"` keeps the vendored slanky low-level policy in control

If `role` is omitted, `SemanticCogAgentPolicy` still chooses a role from the current objective and agent budget when
the semantic executor is active.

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
{
    "note": "starter_slanky",
    "metadata": {"delegate_policy": "slanky"},
}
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

The policy code is not the only review source. `PilotAgentPolicy` also monitors the semantic executor and can enqueue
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

The runtime currently has two low-level execution paths for actual gameplay.

Default starter path:

- when `metadata.delegate_policy == "slanky"`, `PilotAgentPolicy` delegates actions directly to the vendored
  `SlankyPolicy`
- the cyborg runtime still owns `main.py`, artifacts, transcripts, reviews, and the decision about when to keep or
  remove that delegate

Semantic path:

- when no delegate is active, `SemanticCogAgentPolicy` executes the directive
- it:

- sanitizes the returned directive
- chooses a role when the directive omits one
- updates shared world state from visible entities
- handles low-level navigation, mining, deposits, retreating, gear pickup, junction alignment, and scrambling
- tracks current subtask, target, oscillation, and other low-level telemetry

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
