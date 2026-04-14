# Cognitive Substrate Working Roadmap

## Goal

Use the cognitive substrate to improve CoGsGuard-style agents, with Four Score as the standing evaluation target.

Four Score is not a one-off phase. It is the continuous benchmark used to decide whether substrate changes matter in the
game setting we care about.

The main research directions, in priority order, are:

1. transfer
2. planning
3. further exploration improvements, including noise-TV hardening
4. communication

Each direction should produce candidates that periodically return to Four Score for evaluation.

Experiment results should be recorded in the relevant cognitive-substrate markdown as well as in PR bodies. PR
descriptions are useful review artifacts, but the durable record should live in this docs folder so later substrate work
does not have to reconstruct results from closed PRs.

Each active research direction should maintain a living research timeline in this folder using the
`tr.research-timeline-doc` skill. That document should start from the initial approach, then append dated entries for
each improvement with text equations, motivation, exact algorithmic change, baseline comparison, quantitative evidence,
caveats, decision, and the next discriminating experiment. The exploration thread is tracked in
[exploration-research.md](exploration-research.md); transfer, planning, and communication should follow the same pattern
as they move from roadmap to active experiments.

## Standing Evaluation: Four Score

The main ongoing target is [cogsguard_four_score.py](../../../../recipes/experiment/cogsguard_four_score.py).

Why Four Score:

- it uses [FourScoreMission](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/missions/four_score.py), which
  is Machina1-style gameplay with four corner teams
- it defaults to `32` agents, `4` teams, and `8` cogs per team
- it is large enough that discovery, territorial expansion, economy, and role sequencing all matter
- it exposes the aggregate progress metric `env_game/four_score/aligned.junction.held.avg`

The live-style evaluation surface is
[four_score.py](../../../../app_backend/src/metta/app_backend/tournament/referees/four_score.py):

- `32` agents
- `4` teams
- `8` agents per team
- rotating corner assignments

Four Score should be measured continuously for:

- plain PPO
- current cognitive substrate
- `count(psi) + successor prediction error`
- future transfer/planning/communication variants

Primary Four Score metrics:

- `env_game/four_score/aligned.junction.held.avg`
- final reward
- early chain discovery
- team resource flow
- role acquisition and role-switch behavior
- unique cells visited and frontier distance

Regular CoGsGuard / `machina_1` remains important, but mainly as a transfer and compatibility check, not the first
training target.

## Direction 1: Transfer

Transfer is the first research priority because it most directly tests the cognitive-substrate thesis.

The claim is not only that the substrate explores better. The stronger claim is:

- the substrate learns reusable long-horizon structure
- that structure should reduce adaptation cost when rewards, layouts, team scales, or game pressures change

### Current Gap

The value function still primarily comes from the RL route, not from successor features.

That weakens the transfer story because the policy is not forced to value states through the reusable successor
representation.

### Next Architecture Step

Add an optional SF critic.

Start simple:

```text
V_sf = f(psi)
```

Then test the more canonical successor-feature form:

```text
r_hat = w^T phi
V_hat = w^T psi
```

This matches the standard SF transfer intuition: if dynamics stay related but reward changes, adapt the reward readout
instead of relearning the entire representation.

### Transfer Experiments

Use Four Score as the pretraining and evaluation anchor.

Initial matrix:

1. PPO from scratch
2. current substrate from scratch
3. substrate pretraining + current RL critic
4. substrate pretraining + RL critic plus SF critic
5. substrate pretraining + SF-dominant critic if stable

Transfer axes:

1. reward transfer
   - default Four Score reward
   - FourScore-compatible dense mining/economy shaping
   - later, CoGsGuard reward variants from
     [reward_variants.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/train/reward_variants.py)
2. scale transfer
   - `cogs_per_team` changes such as `1`, `2`, `4`, `8`
   - team count changes where supported
3. layout transfer
   - Four Score
   - `machina_1`
   - `arena`
   - fixed maps from the CoGsGuard recipe
4. pressure transfer
   - event profiles from
     [cvc_curriculum.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/train/cvc_curriculum.py)
   - this is mostly for regular CoGsGuard, because Four Score currently uses no-clips four-corner gameplay

Transfer metrics:

- adaptation speed
- sample efficiency
- final Four Score score
- fine-tuning instability
- performance retained when substrate components are frozen or partially frozen

### Transfer Gate

Advance this direction only if the SF critic or SF readout improves at least one of:

- faster adaptation after reward or scale change
- better final Four Score performance after transfer
- less instability during fine-tuning
- better performance with frozen or partially frozen substrate representations

## Direction 2: Planning

Planning is the second research priority.

The planning work should stay inside the cognitive-substrate benchmark suite rather than moving to a separate generic
CoGsGuard suite.

Current planning category surfaces:

- category registration in
  [benchmark.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/benchmark.py)
- mission export in
  [`__init__.py`](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/__init__.py)
- current planning missions in
  [planning.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/planning.py)
- mission defaults in
  [common.py](../../../../packages/cogames/src/cogames/games/cogs_vs_clips/evals/cognitive_substrate/common.py)

### Existing Planning Tasks

The current cognitive-substrate planning suite is:

- `planning_unlock_chain_easy`
- `planning_unlock_chain_medium`
- `planning_unlock_chain_hard`

These are useful, but limited:

- single-agent
- abstract rather than CoGsGuard-native
- vibe-off and combat-off

They should remain as the abstract planning gate, but they should not be the headline planning benchmark.

### Expanded Planning Suite

The planning suite should become a ladder.

#### Tier 0: Primitive Gates

Use existing generic diagnostics only as prerequisite gates:

- navigation / delivery
- charge-up
- memory

These are debugging filters, not the planning score.

#### Tier 1: Abstract Single-Agent Planning

Keep:

- `planning_unlock_chain_easy`
- `planning_unlock_chain_medium`
- `planning_unlock_chain_hard`

Purpose:

- sequential dependency solving
- backtracking cost
- local replanning

#### Tier 2: Solo CoGsGuard Planning

Add single-agent CoGsGuard-native tasks:

- `planning_mine_then_deposit_easy/medium/hard`
- `planning_mine_then_align_solo_easy/medium/hard`
- `planning_scramble_then_align_solo_easy/medium/hard`
- `planning_local_role_switch_easy/medium/hard`

Purpose:

- move from abstract unlock chains to real CoGsGuard prerequisite chains
- test whether the agent can sequence mine, deposit, scramble, align, and role changes with actual mechanics

#### Tier 3: Join Planning

This should become the main planning benchmark.

Add multi-agent tasks:

1. `planning_scout_plus_miner_find_then_mine_easy/medium/hard`
   - scout discovers profitable extractor region
   - miner reaches and exploits it
2. `planning_mine_share_then_align_easy/medium/hard`
   - team first establishes resource flow
   - then converts shared resources into aligned territory
3. `planning_scramble_then_align_easy/medium/hard`
   - team neutralizes enemy pressure
   - then captures the newly safe junction
4. `planning_role_switch_chain_k2`
   - reassignment under changing local affordances for 2 agents
5. `planning_role_switch_chain_k4`
   - same pattern for a small team

Purpose:

- test long-horizon sequencing with actual multi-agent dependencies
- test whether successor structure helps role coordination, not just pathing

#### Tier 4: Integrated Planning

Add small-team integrated planning missions:

- `planning_mine_align_scramble_rotation_easy/medium/hard`
- `planning_expand_and_hold_frontier_easy/medium/hard`

Purpose:

- longer chains rather than one isolated prerequisite
- bridge from diagnostic planning into Four Score behavior

### Planning Metrics

Planning success should be stage-aware:

- time to chain completion
- number of successful prerequisite transitions
- failure stage in the chain
- final territorial outcome
- role-switch timing
- incorrect action attempts before preconditions are satisfied

Headline planning score should be weighted toward Tier 3 and Tier 4.

### Planning Gate

Advance this direction only if the substrate improves:

- join-task completion
- chain reliability
- long-horizon role sequencing
- downstream Four Score behavior after the diagnostic improvement

## Direction 3: Exploration And Noise-TV Hardening

Exploration remains essential for Four Score because useful economy and frontier chains are spatially distributed.

The detailed exploration research record is [exploration-research.md](exploration-research.md). That file is the source
of truth for formulas, baselines, benchmark tables, and future exploration-result updates.

The current best intrinsic is:

```text
count(psi) + successor prediction error
```

Conceptually:

- keep successor-space count novelty
- replace raw successor change with action-conditioned next-successor prediction error

This is better than raw `delta(psi)` because it asks whether the next successor state was surprising given the action,
not merely whether `psi` changed.

### Noise-TV Caveat

Successor prediction error is not a complete solution to spurious curiosity.

If the environment contains irreducible stochasticity, raw successor prediction error can still become a noise-TV bonus:

- the future remains hard to predict
- the agent gets intrinsic reward
- but the unpredictability may not be useful or controllable

For Four Score and CoGsGuard this risk is lower than in highly stochastic domains, but it should remain explicit in the
roadmap.

### Preferred Fix Path

If noise-TV behavior appears, do not abandon successor prediction. Harden it.

Preferred order:

1. successor-predictor disagreement
   - use ensemble disagreement in next-`psi` prediction space
   - reward reducible uncertainty rather than realized error
2. controllability gating
   - pay curiosity mostly where actions change predicted future structure
3. learning-progress variants
   - reward prediction improvement rather than persistent absolute error

### Exploration Experiments

Four Score exploration should run continuously, but it is not the first architecture priority after this rewrite.

Initial comparison:

1. PPO
2. current cognitive substrate
3. `count(psi) + successor prediction error`
4. later, disagreement or controllability-gated variants if needed

Key metrics:

- early extractor discovery
- team resource flow
- first aligned junction
- frontier depth
- unique cells visited
- `env_game/four_score/aligned.junction.held.avg`

### Exploration Gate

Advance only if exploration improves useful chain discovery and Four Score progress, not merely raw movement or map
coverage.

## Direction 4: Communication

Communication is important, but it should come after transfer and planning.

The communication claim should not be forced into the main benchmark until we can isolate information-sharing failures.

### Communication Diagnostics

Add explicit information-asymmetry tasks only when needed:

1. `hidden_resource_handoff`
   - one agent observes a profitable extractor region
   - another agent must exploit it without direct visibility
2. `frontier_alert`
   - one agent sees a safe expansion path
   - another must act on that signal
3. `distributed_role_assignment`
   - different agents observe different local affordances
   - the team must coordinate role choices
4. `threat_handoff`
   - one agent detects pressure
   - another role must respond in time

Metrics:

- time between information availability and downstream action
- performance with communication enabled
- performance with communication disabled
- value under communication cost or budget

### Communication Gate

Advance only if explicit communication adds measurable value beyond implicit coordination.

## Continuous Evaluation Loop

Every research direction should feed back into Four Score.

Candidate promotion loop:

1. implement the capability change or diagnostic
2. verify it on the smallest relevant diagnostic
3. run a small Four Score gate
4. promote to default Four Score if the gate is positive
5. run transfer or compatibility checks against regular CoGsGuard when relevant
6. append the result table, protocol, interpretation, and decision to the relevant cognitive-substrate markdown

This prevents the roadmap from becoming disconnected from the final benchmark.

## Near-Term Order

1. Implement optional SF critic and run the first transfer pilot.
2. Keep Four Score evaluation running as the standing scoreboard.
3. Expand the cognitive-substrate planning suite only where it explains or predicts Four Score failures.
4. Continue exploration work with `count + successor prediction error`, but harden against noise-TV only if the failure
   appears.
5. Add communication diagnostics after transfer and planning expose information-sharing as a bottleneck.

## Summary

The full cognitive substrate plan is:

- Four Score is the continuous final evaluation target.
- Transfer is the first research direction because it directly tests reusable successor structure.
- Planning is second, focused on CoGsGuard-native prerequisite chains inside the cognitive-substrate suite.
- Exploration remains active, with `count + successor prediction error` as the current best starting point and
  disagreement/controllability as the noise-TV fix path.
- Communication comes after transfer and planning, once explicit information-sharing is the clear bottleneck.
