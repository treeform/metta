# Cognitive Substrate Roadmap for CoGsGuard

## Goal

Use the cognitive substrate to improve the benchmark that actually matters: CoGsGuard and its variants.

The roadmap is intentionally split into two tracks:

1. `Run now`
   - use the substrate pieces that already work and start real CoGsGuard experiments immediately
2. `Build next`
   - use diagnostic tasks to develop the substrate capabilities that are still missing or not yet validated:
     planning, transfer, and explicit multi-agent communication

This split is important because the current substrate work already has one component that looks useful for exploration,
but the full CoGsGuard claim is larger than exploration.

## Benchmark Facts

CoGsGuard is a dense-reward territorial-control game, but it is still exploration-hard in practice.

Why:

- the map is large and profitable chains are spatially distributed
- miners still need to discover useful extractors
- aligners and scramblers still need to discover feasible expansion frontiers
- clips pressure and day-cycle pressure change what is profitable over time
- role specialization means the agent must discover not only locations, but also which role sequence is useful

The spec makes the key structure explicit:

- dense per-tick territorial reward in [0009-cogsguard.md](../../../specs/0009-cogsguard.md)
- role interdependence across miner, aligner, scrambler, and scout in [0009-cogsguard.md](../../../specs/0009-cogsguard.md)
- shared team inventory and clips pressure in [0009-cogsguard.md](../../../specs/0009-cogsguard.md)

The strongest current training prior is also clear:

- the main stable recipe is [recipes/experiment/cogsguard.py](../../../../recipes/experiment/cogsguard.py)
- the best current control is BC + PPO with the smart-gear scripted teacher
- see [training-and-submission-guide.md](../../../../cogames-agents/docs/training-and-submission-guide.md)
- see [wandb-analysis-cogsguard-training.md](../../../../cogames-agents/docs/wandb-analysis-cogsguard-training.md)

So the substrate program should not assume one single regime. It should support both:

- teacher-assisted ceiling training
- teacherless autonomous discovery

## Current Substrate Starting Point

The substrate component that currently has the strongest evidence is:

- `count(psi) + successor prediction error`

Conceptually:

- keep the count-style successor novelty term
- replace raw successor change with action-conditioned successor prediction error

This matters because the old intrinsic rewarded temporal change in successor features, while the new term rewards
unexpected successor change given the chosen action.

That makes it a much better fit for large-map teacherless discovery than the old raw `delta(psi)` term.

The immediate implication is:

- if we want to start teacherless CoGsGuard experiments now, `count + successor prediction error` is the first
  substrate variant worth trying

### Important Caveat: Noise-TV Risk

`count + successor prediction error` is better than raw `delta(psi)`, but it is not a universal fix for spurious
curiosity.

Why it is better:

- the old intrinsic rewarded raw temporal change in successor features
- the new intrinsic rewards mismatch between predicted and realized successor features conditioned on the chosen action
- so it is closer to transition surprise than to generic state drift

Why the caveat still matters:

- if the environment contains irreducible stochasticity, raw successor prediction error can still become a noise-TV
  bonus
- in that case the agent can keep collecting intrinsic reward from futures that are unpredictable but not actually
  useful to control

For CoGsGuard, this risk is likely smaller than in highly stochastic domains because the environment is mostly
structured and strategic. But it should still be treated as a known failure mode for teacherless discovery on large
maps.

If this appears in practice, the preferred fix is not to abandon successor prediction. The preferred fix is to stop
rewarding raw prediction error and instead reward reducible uncertainty:

1. successor-predictor disagreement in successor space
   - replace single-model raw error with an ensemble disagreement signal over next-`psi` predictions
2. controllability gating
   - only pay strong curiosity when actions actually change the predicted future structure
3. learning-progress variants
   - favor prediction improvements over absolute persistent error

So the substrate roadmap should treat `count + successor prediction error` as:

- the current best teacherless CoGsGuard starting point
- but not yet the final intrinsic if stochasticity becomes a dominant source of curiosity reward

## Direction A: Run CoGsGuard Now

This direction uses the current real benchmark and only the substrate pieces that already exist.

### A1. Teacherless Discovery Track

This is the most important new experiment.

Hypothesis:

- teacherless CoGsGuard still needs intrinsic motivation even with denser reward shaping
- `objective_mine + count_plus_spe` should improve discovery of the mine -> deposit/share -> align/scramble -> hold
  chain relative to both plain PPO and the current substrate baseline

Starting configuration:

- recipe: [recipes/experiment/cogsguard.py](../../../../recipes/experiment/cogsguard.py)
- no teacher
- reward variant: `objective_mine`
- same default layout and rollout machinery as the normal CoGsGuard training entrypoint

Initial comparison matrix:

1. default policy PPO
2. cognitive substrate with current baseline intrinsic
3. cognitive substrate with `count + successor prediction error`

Recommended rollout ladder:

1. `arena` first
   - cheaper gate
   - validate that the intrinsic is helping discovery at all
2. `machina_1` second
   - this is the real environment shape that matters
3. event profile sweep after one winner exists
   - `events_baseline`
   - `events_no_clips`
   - `events_fast_clips_short_day`
   - `events_slow_clips_long_day`

The available event profiles already exist in [cvc_curriculum.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/train/cvc_curriculum.py).

Primary metrics:

- `overview/reward`
- `env_game/cogs/aligned.junction.held`
- `env_agent/heart.gained`

Required discovery metrics to add or track:

- time to first extractor contact
- time to first successful deposit
- time to first aligned junction
- time to first scrambled enemy junction
- role acquisition counts
- team resource deposited
- unique cells visited
- max distance from spawn
- frontier depth from base

Success criterion:

- the winning intrinsic should improve chain discovery and territorial progress, not merely cause more wandering

### A2. Teacher-Assisted Ceiling Track

This track is not about autonomous discovery. It is about improving the strongest current CoGsGuard training path.

Hypothesis:

- with a strong teacher, the substrate is more likely to help as a predictive or value-learning scaffold than as a
  curiosity engine

Control:

- BC + PPO with `metta://policy/cogsguard?gear=10`

Initial comparison matrix:

1. current control recipe
2. control + substrate auxiliaries only
3. control + substrate auxiliaries + intrinsic, only if A1 already shows that intrinsic is net positive

Use cases:

- leaderboard-facing ceiling runs
- assessing whether the substrate helps optimization when exploration is less of a bottleneck

Decision rule:

- if intrinsic helps in teacherless but hurts under teacher, keep it for autonomous runs and leave it off in the
  teacher-assisted path

### A3. CoGsGuard Evaluation Ladder

The full evaluation order for Direction A should be:

1. local `arena` gate
2. local `machina_1` gate
3. event-profile variation
4. fixed-map stress
5. true pairing and self-play evaluation

The existing tournament referee surface already gives the relevant live configurations:

- 2v6
- 6v2
- 4v4

See [app_backend/src/metta/app_backend/tournament/referees/cogsguard.py](../../../../app_backend/src/metta/app_backend/tournament/referees/cogsguard.py).

This means the final CoGsGuard claim should never stop at single-policy reward on one map.

## Direction B: Build Missing Capabilities With Diagnostics

This direction is for claims we do not yet have:

- planning
- transfer
- explicit multi-agent communication

The principle is:

- use CoGsGuard-specific tasks where possible
- only invent new diagnostics when the existing recipe and variant surfaces do not isolate the capability

### B1. Planning Diagnostics

The training-tree draft already describes the right shape:

- atomic mechanics first
- then join mechanics

See [0027-cogsguard-training-tree-autocurricula.md](../../../specs/0027-cogsguard-training-tree-autocurricula.md).

Existing atomic helpers already exist:

- `miner`
- `aligner`
- `scout`
- `scrambler`

See [recipes/experiment/cogsguard.py](../../../../recipes/experiment/cogsguard.py).

The planning benchmark should stay inside the cognitive substrate suite rather than moving to a separate generic
CoGsGuard suite.

Current planning category surfaces:

- category registration in [benchmark.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/benchmark.py)
- current mission export in [__init__.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/__init__.py)
- current planning missions in [planning.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/planning.py)
- mission defaults in [common.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/common.py)

That current cognitive-substrate planning category is still minimal:

- `planning_unlock_chain_easy`
- `planning_unlock_chain_medium`
- `planning_unlock_chain_hard`

These are useful and should stay, but they are all:

- single-agent
- abstract rather than CoGsGuard-native
- vibe-off and combat-off

So the right move is to expand the existing cognitive-substrate planning category into a ladder rather than replacing
it.

#### Planning Suite Ladder

##### Tier 0: Primitive gates

Keep the existing generic primitives as prerequisite gates:

- navigation / delivery diagnostics
- charge-up
- memory

These stay outside the headline planning score, but they remain useful failure filters before interpreting planning
results.

##### Tier 1: Abstract single-agent planning

Keep the existing unlock-chain tasks as the base planning gate:

- `planning_unlock_chain_easy`
- `planning_unlock_chain_medium`
- `planning_unlock_chain_hard`

Agent count:

- single-agent

Purpose:

- sequential dependency solving
- backtracking cost
- generic local replanning

##### Tier 2: Solo CoGsGuard planning

Add CoGsGuard-native single-agent tasks to the same cognitive-substrate planning category:

- `planning_mine_then_deposit_easy/medium/hard`
- `planning_mine_then_align_solo_easy/medium/hard`
- `planning_scramble_then_align_solo_easy/medium/hard`
- `planning_local_role_switch_easy/medium/hard`

Agent count:

- single-agent

Purpose:

- move from abstract unlock chains to real CoGsGuard prerequisite chains
- test whether the agent can sequence mine, deposit, scramble, align, and local role changes with actual game
  mechanics

##### Tier 3: Join planning

This should become the main cognitive-substrate planning benchmark.

Add:

1. `planning_scout_plus_miner_find_then_mine_easy/medium/hard`
   - scout discovers profitable extractor region
   - miner reaches and exploits it
2. `planning_mine_share_then_align_easy/medium/hard`
   - team first establishes resource flow
   - then converts shared resources into aligned territory
3. `planning_scramble_then_align_easy/medium/hard`
   - team first neutralizes enemy pressure
   - then captures the newly safe junction
4. `planning_role_switch_chain_k2`
   - explicit reassignment under changing local affordances for 2 agents
5. `planning_role_switch_chain_k4`
   - same pattern for a small team

Agent count:

- mostly multi-agent
- `2` agents for the scout/miner, mine/share/align, and scramble/align joins
- `2` or `4` agents for role-switch chains depending on difficulty

Purpose:

- test long-horizon sequencing with actual multi-agent dependencies
- test whether successor-based structure is helping role coordination and not just single-agent pathing

##### Tier 4: Integrated planning

Add larger compositional planning missions to the same cognitive-substrate planning category:

- `planning_mine_align_scramble_rotation_easy/medium/hard`
- `planning_expand_and_hold_frontier_easy/medium/hard`

Agent count:

- `3-4` agents

Purpose:

- longer chains rather than one isolated prerequisite
- transition from join tasks into small-team integrated CoGsGuard play

Planning success metrics should be task-specific, for example:

- time to chain completion
- number of successful prerequisite transitions
- failure mode location in the chain
- final territorial outcome

Headline planning score should be weighted toward:

- Tier 3 join planning
- Tier 4 integrated planning

while Tier 0 and Tier 1 remain gates and debugging surfaces.

The planning claim should be:

- substrate improves long-horizon sequencing under partial observability and large spatial layout

not merely:

- substrate gets higher shaped reward on a toy task

### B2. Transfer Diagnostics

Transfer should be tested before explicit communication work.

The correct transfer axes already exist in the repo:

1. reward transfer
2. event-profile transfer
3. layout transfer

Use the existing surfaces:

- reward variants in [reward_variants.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/train/reward_variants.py)
- event profiles in [cvc_curriculum.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/train/cvc_curriculum.py)
- fixed maps and eval-map inclusion in [recipes/experiment/cogsguard.py](../../../../recipes/experiment/cogsguard.py)

Recommended order:

1. reward transfer
   - `objective_mine`
   - `milestones`
   - `credit`
   - `role_conditional`
2. event transfer
   - baseline
   - fast clips / short day
   - slow clips / long day
   - no clips
3. map transfer
   - `machina_1`
   - `arena`
   - fixed maps

This is where the architecture should change next.

Current issue:

- value is still built from the RL route, not from successor features

Next architectural step for transfer:

- keep the actor unchanged initially
- add an optional SF critic on top of `psi`
- compare:
  - RL critic only
  - RL critic + SF critic
  - SF-dominant critic if stable

Transfer claim to aim for:

- the substrate should reduce adaptation cost when reward or environment pressure changes but the underlying dynamics
  remain related

### B3. Multi-Agent Communication Diagnostics

This should come after planning and transfer.

Reason:

- the CoGsGuard spec intentionally de-emphasizes vibes as core mechanics
- the main unsolved benchmark pain is currently planning plus large-map discovery, not explicit communication bandwidth

So the communication claim should not be forced into the core CoGsGuard benchmark first.

If explicit communication is still a target, propose new diagnostics that isolate it:

1. `hidden_resource_handoff`
   - one agent observes a profitable extractor region
   - another agent must exploit it without direct visibility
2. `frontier_alert`
   - one agent sees a safe expansion path
   - another must act on that signal
3. `distributed_role_assignment`
   - different agents observe different local affordances
   - team must coordinate role choices
4. `threat_handoff`
   - one agent detects clips pressure
   - a scrambler or aligner must respond in time

Communication success metrics:

- time between information availability and correct downstream action
- performance drop when communication channel is disabled
- value of communication under budget constraints

Only after these diagnostics are real should the substrate make a strong communication claim.

## Architecture Sequencing

The substrate architecture changes should follow the benchmark plan, not the other way around.

### Keep Now

- current actor route
- current teachered CoGsGuard control recipe
- current `count + successor prediction error` intrinsic for teacherless discovery experiments

### Add Next

1. better CoGsGuard-specific discovery metrics
2. explicit planning join tasks
3. SF critic for transfer
4. if needed, noise-TV hardening of the intrinsic via successor-disagreement and controllability gating

### Add Later

1. explicit communication tasks
2. communication budget experiments
3. explicit multi-agent substrate claims

## Suggested Experiment Program

### Phase 1: Immediate CoGsGuard runs

1. teacherless `arena`, `objective_mine`
   - PPO
   - old substrate
   - `count + SPE`
2. promote winner to `machina_1`
3. run baseline vs winner on `events_baseline` and `events_no_clips`

### Phase 2: Planning diagnostics

1. formalize atomic role metrics around the existing role helpers
2. add join tasks:
   - scout+miner
   - mine+align
   - scramble+align
   - role-switch chain
3. test whether the winning Phase 1 substrate variant actually improves chain completion

### Phase 3: Transfer

1. add optional SF critic
2. pretrain on one reward/event/layout setting
3. transfer across:
   - reward variants first
   - event profiles second
   - layouts/maps third

### Phase 4: Communication

1. build explicit information-sharing diagnostics
2. test communication value with and without channel cost
3. only then fold the result back into broader CoGsGuard claims

## Decision Gates

The plan should only advance if each stage clears the right bar.

### Gate A: Teacherless CoGsGuard

Advance only if the substrate improves:

- early chain discovery
- aligned junction progress
- final reward

without relying on a teacher

### Gate B: Planning

Advance only if the substrate improves:

- join-task completion
- chain reliability
- long-horizon role sequencing

not just isolated atomic skills

### Gate C: Transfer

Advance only if the substrate reduces:

- adaptation time
- sample complexity
- or fine-tuning instability

across reward, event, or layout shifts

### Gate D: Communication

Advance only if explicit communication adds measurable value beyond the already-improved planning and transfer substrate

## Summary

The roadmap is:

1. run CoGsGuard now with the substrate pieces that already work
2. treat planning as the next missing claim
3. treat transfer as the next architectural milestone
4. leave explicit multi-agent communication until after the planning and transfer story is real

The most important immediate experiment is:

- teacherless CoGsGuard
- `objective_mine`
- compare PPO, current substrate, and `count + successor prediction error`

because that is the shortest path from the current exploration win to a real CoGsGuard substrate result.
