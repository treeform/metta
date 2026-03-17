# Remaining Hybrid Cyborg Surface Cleanup

> **Status:** In Review **Author:** Richard + Codex **Created:** 2026-03-15

## Summary

Narrow the remaining hybrid / LLM-driven Cogsguard cleanup so the code matches the architecture in
[0031-mettagrid-semantic-agent-layer](./0031-mettagrid-semantic-agent-layer.md) and the follow-up salvage plan in
[0032-cogsguard-llm-audit-plan](./0032-cogsguard-llm-audit-plan.md) without re-planning work that already landed on
`main`.

As of 2026-03-16, `main` already absorbed three major pieces of the original cleanup direction:

- `#9319`: semantic policy evaluation moved into `cog-cognition`
- `#9322`: trajectory analysis moved into `cog-cognition`
- `#9327`: Anthropic pilot session plumbing moved into `cog_cyborg.runtime.anthropic_pilot`

This spec now focuses only on the cleanup still missing after those merges: clearer public naming, better placement
for generic review contracts, smaller Anthropic runtime/policy modules, a split semantic baseline, and less
concentrated tests.

## Problem

The current hybrid surface is functional, but the remaining live-runtime and semantic-policy code is still concentrated
in a few files that carry too many jobs:

- `cog-cyborg/src/cog_cyborg/policy/anthropic_pilot.py`: 628 lines
- `cog-cyborg/src/cog_cyborg/runtime/anthropic_pilot.py`: 833 lines
- `cog-cyborg/src/cog_cyborg/policy/semantic_cog.py`: 1658 lines
- `cog-cyborg/src/cog_cyborg/runtime/pilot.py`: 911 lines
- `cog-cyborg/tests/test_anthropic_pilot.py`: 1318 lines

That concentration causes several cleanup problems:

- public naming is muddy
  - the real public class is `AnthropicCyborgPolicy`
  - docs and conversation still drift between `hybrid`, `pilot`, and `cyborg`
- generic review protocol types live under a provider namespace
  - `cog_cyborg.providers.models` defines `CodeReviewRequest` and `CodeReviewResponse`
  - those are runtime review contracts, not Anthropic-specific provider types
- `AnthropicPilotSession` was extracted, but `runtime/anthropic_pilot.py` still mixes several concerns
  - provider bootstrapping
  - SDK augmentation and opening-objective tracking
  - review prompt construction
  - runtime rewrite bookkeeping
- `AnthropicPilotAgentPolicy` mixes semantic baseline execution with runtime telemetry heuristics
  - oscillation detection
  - extractor fixation
  - bias mismatch
  - multiple stagnation review cooldown systems
- `SemanticCogAgentPolicy` is also too large
  - world model
  - shared target claims
  - pathfinding
  - retreat logic
  - role-specific action selection
  - macro-directive handling

This is not just a style issue. It makes later work harder:

- it is difficult to tell what belongs to the generic runtime versus the Anthropic integration
- tests are organized around giant files instead of stable concepts
- higher-level cognition code still depends on a few oversized runtime/semantic entrypoints

## Solution

Keep the same three root packages, but tighten their responsibilities:

- `mettagrid-sdk`
  - semantic SDK contracts and game-owned surfaces only
- `cog-cyborg`
  - runtime, live bundle execution, memory/artifacts, provider adapters, and policy entrypoints only
- `cog-cognition`
  - planning, reflection, evals, diagnostics, and benchmark harnesses above the runtime

Inside those packages, finish the remaining internal splits so the public entrypoints become thin wiring layers and the
already-landed `cog-cognition` moves do not need to keep reaching through giant runtime/semantic files.

## Goals

- [ ] Make the public naming consistent around `AnthropicCyborgPolicy` and stop using `pilot` / `hybrid` as ambiguous
      public terms.
- [ ] Move generic runtime review contracts out of `cog_cyborg.providers.models` and under a runtime-owned module.
- [ ] Reduce `policy/anthropic_pilot.py` and `runtime/anthropic_pilot.py` into thinner wiring layers plus focused
      helper modules.
- [ ] Split `semantic_cog.py` by responsibility so the semantic baseline becomes understandable without reading one
      1600-line file.
- [ ] Split `test_anthropic_pilot.py` by concept so runtime, prompt, and policy wiring behavior are easier to verify.
- [ ] Keep behavior unchanged during the boundary cleanup; this is a structural simplification pass, not a prompt-tuning
      or policy-logic rewrite.

## Acceptance Matrix

The cleanup is only done when all of these still work after the remaining file moves:

| Surface | Minimum acceptance check |
| --- | --- |
| Policy registration | `resolve_policy_class_path(...)` still resolves the short names and class paths used by CLI/URI loading for `AnthropicCyborgPolicy` and related live-policy entrypoints. |
| Live runtime behavior | `AnthropicPilotSession` and the runtime-review path keep their current scheduling and rewrite-trigger behavior. |
| Semantic eval harness | Existing cognition-owned semantic eval scenarios still produce the same shape of outputs after the runtime/semantic cleanup. |
| Trajectory diagnostics | Existing cognition-owned trajectory report rendering still produces the same report artifacts after the runtime/semantic cleanup. |
| End-to-end smoke path | One smoke rollout still exercises the public live-policy entrypoint against Cogsguard end-to-end. |

## Non-Goals

- Re-doing the already-landed `#9319`, `#9322`, or `#9327` extractions.
- Creating several new root packages such as `cog-pilot`, `cog-review`, or `cog-diagnostics` immediately.
- Changing the external policy short names in the same pass unless necessary for naming consistency.
- Rewriting the semantic policy's gameplay strategy while doing the module split.
- Combining boundary cleanup with the separate SDK-surface work from `0032`, except where runtime code needs to consume
  the SDK surfaces that already landed.

## Design

### Already Landed On `main`

The broader cleanup direction is still correct, but these parts no longer belong in this branch:

- `#9268`
  - extracted `cog-cognition` as the higher-level cognition package
- `#9319`
  - moved semantic policy evaluation models, harnesses, and tests into `cog_cognition.evals`
- `#9322`
  - moved offline trajectory analysis into `cog_cognition.analysis`
- `#9327`
  - moved Anthropic pilot session plumbing into `cog_cyborg.runtime.anthropic_pilot`

The remaining plan should build on those merges rather than restating them as future work.

### Root Package Recommendation

Do not add more top-level workspace packages yet. Use the three we already have.

#### `mettagrid-sdk`

Keep this as the owner of:

- `MettagridSDK` contracts
- game semantic adapters
- prompt / helper / progress surfaces that are game-owned rather than runtime-owned

This aligns with `0032`, which already identifies `CogsguardSemanticSurface`, progress, scenarios, and learnings as
SDK work rather than cyborg-runtime work.

#### `cog-cyborg`

Narrow this package to the actual in-cog runtime layer:

- bounded `step(sdk)` execution
- live bundle artifacts
- memory and scratchpad implementations
- provider adapters and auth helpers
- public live-policy entrypoints such as `AnthropicCyborgPolicy`
- the semantic baseline policy implementation that the live runtime wraps

This package is no longer the owner of offline eval harnesses or standalone diagnostics. The remaining cleanup is about
making its runtime and semantic entrypoints smaller and more honest.

#### `cog-cognition`

Promote this package from "optional extras exist here" to the real home for logic above the runtime:

- planning
- reflection
- eval harnesses
- scenario and probe models
- trajectory analysis
- benchmark/reporting code

This is already where planner, reflection, evals, and trajectory analysis live. The remaining cleanup is to make the
runtime/semantic contracts they consume smaller and more intentional.

Dependency direction should be explicit:

- `cog_cognition` may depend on thin runtime/semantic contracts from `cog-cyborg`
- `cog-cyborg` must not depend back on `cog_cognition`

That means follow-on cleanup should extract smaller stable contracts instead of leaving cognition-owned code reaching
through giant runtime and semantic modules.

### Keep In `cog-cyborg`, But Split It

Keep these responsibilities in `cog-cyborg`, but split them into clearer internal modules.

Recommended target shape:

```text
cog-cyborg/
  src/cog_cyborg/
    providers/
      anthropic.py
      config.py
      secrets.py
    runtime/
      anthropic_backend.py
      anthropic_prompt_builder.py
      anthropic_session.py
      artifacts.py
      execution.py
      live_bundle.py
      models.py
      review_models.py
    semantic/
      policy.py
      world_model.py
      navigation.py
      targeting.py
      pressure.py
      macro.py
    memory/
```

Do not default to broad compatibility re-exports. Update callsites and registration tables in the same pass.

If one temporary shim is unavoidable for stack management, make it explicit and short-lived:

- allow only `cog_cyborg.policy.anthropic_pilot.AnthropicCyborgPolicy` to re-export the new home for one follow-up PR
- delete that shim as soon as `resolve_policy_class_path(...)`, tests, and callsites have been migrated

### Anthropic Cyborg Cleanup Plan

The remaining Anthropic runtime and policy files should be split by responsibility.

#### 1. Thin Public Entry File

Keep one small public file that exports:

- `AnthropicCyborgPolicy`
- `AnthropicPilotSession` only if we still want it public for tests

This file should only do wiring and re-exports.

Policy registration needs to stay explicit during this move:

- keep `resolve_policy_class_path(...)` short-name behavior stable throughout the refactor
- if `AnthropicCyborgPolicy` moves behind a new entry file, update the registry/import-path tests and CLI/URI loading
  callsites in the same change
- do not leave hidden aliases behind once the new public path is wired

#### 2. Review Backend And Prompt Builder

`runtime/anthropic_pilot.py` currently still bundles backend behavior, prompt building, and session-specific state.
Split those concerns:

- `anthropic_backend.py`
  - Anthropic request execution
  - JSON response coercion retry
  - provider response metadata extraction
- `anthropic_prompt_builder.py`
  - static and semi-static review prompt construction
- `anthropic_session.py`
  - session state, SDK construction, generation bookkeeping, and runtime log scheduling

Prompt-content changes should not require reading session lifecycle or provider-retry code in the same file.

#### 3. Runtime Review Heuristics

Move `_RuntimeObservation` and all `_is_*stagnant` / `_is_*fixated` / `_productive_bias_mismatch_resource`
heuristics into one `runtime_review.py` module.

That module should own:

- the observation window shape
- detector functions
- cooldown policy
- conversion from detector result to `LogRecord` / `ReviewRequest`

`AnthropicPilotAgentPolicy.step(...)` should only:

1. call the semantic baseline
2. feed the latest observation into the runtime-review subsystem
3. ask whether a review should be scheduled

#### 4. Objective / Shared-Context Tracking

The opening-objective logic in `AnthropicPilotSession._build_sdk(...)` should either:

- move to SDK-owned progress surfaces from `0032`, or
- live in one small interim objective-tracking helper module

It should not stay embedded inside the session class.

### Semantic Baseline Cleanup Plan

`semantic_cog.py` is large enough that cleaning only the Anthropic wrapper would still leave the core baseline too hard
to reason about. That file is now the main remaining structural hotspot.

Recommended split:

- `world_model.py`
  - `KnownEntity`
  - `SharedWorldModel`
  - shared junction memory helpers
- `navigation.py`
  - pathfinding
  - temp block handling
  - unstick logic
- `targeting.py`
  - miner / aligner / scrambler target selection
  - sticky-target logic
  - target-claim logic
- `pressure.py`
  - pressure budgets
  - pressure metrics
  - retreat / risk helpers
- `macro.py`
  - directive sanitization
  - macro snapshots
  - role / objective-independent helpers
- `policy.py`
  - `SemanticCogAgentPolicy`
  - orchestration only

This keeps the semantic baseline readable and also makes the Anthropic wrapper easier to understand, because it no
longer subclasses a 1600-line file with unrelated helpers embedded in it.

### Review Contract Cleanup

`cog_cyborg.providers.models` currently defines `CodeReviewRequest` and `CodeReviewResponse`, but these are not
provider-specific. They are the live runtime's review contract.

Move them into `cog_cyborg.runtime.review_models`.

Keep `providers/anthropic.py` focused on actual Anthropic client integration.

Similarly:

- move `provider_utils.py` under `providers/config.py`
- move `secret_utils.py` under `providers/secrets.py`

Those helpers are provider wiring, not package-root concepts.

### Test Cleanup

Mirror the production split in tests:

- split `cog-cyborg/tests/test_anthropic_pilot.py` into:
  - `test_anthropic_session.py`
  - `test_anthropic_prompt_builder.py`
  - `test_runtime_review.py`
  - `test_anthropic_policy_wiring.py`
  - one small live-simulation integration test
- keep `test_semantic_policy.py`, but split it by role / navigation / targeting if it continues to grow

This is important because the current test layout is a second signal that the production files are carrying too many
responsibilities.

### Naming Cleanup

Use these terms consistently:

- `AnthropicCyborgPolicy`
  - the public policy class
- `live policy bundle`
  - the generated `main.py` + artifacts runtime concept
- `runtime review`
  - the telemetry-driven rewrite trigger system
- `semantic baseline`
  - the deterministic `SemanticCogAgentPolicy`

Avoid using `pilot` or `hybrid` as primary public names. They are still fine as historical terms in docs, but not as
the clearest code-level nouns.

## Recommended Order

1. Move `providers.models` into `cog_cyborg.runtime.review_models` and move provider helpers under `providers/`.
2. Split `policy/anthropic_pilot.py` so runtime-review heuristics live outside the policy entrypoint while keeping
   public registration stable.
3. Split `runtime/anthropic_pilot.py` into backend, prompt-builder, and session-focused modules.
4. Split `semantic_cog.py` into semantic submodules so higher-level callers no longer depend on one giant baseline
   file.
5. Split the large Anthropic and semantic tests to match the production module boundaries.
6. Remove any temporary compatibility re-exports once callsites, tests, and policy loading are fully migrated.

## Open Questions

1. Is `MemoryStore` still correctly owned by `cog-cyborg`, or do we eventually want a runtime-agnostic memory-store
   package?
2. Do we want to keep `AnthropicPilotSession` as a public testable API, or make it internal and test through smaller
   public modules instead?
3. Should the long-term public live-policy name become `AnthropicCodeModeCyborgPolicy`, or is `AnthropicCyborgPolicy`
   already clear enough once `pilot` disappears from internals?
4. Should the thin compatibility export in `cog_cyborg.evals` stay temporarily for stack management, or should the
   remaining callers move immediately to `cog_cognition.evals`?
