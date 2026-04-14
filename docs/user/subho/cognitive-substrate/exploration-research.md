# Cognitive Substrate Exploration Research Timeline (2026-04-14)

This document is the active research timeline for cognitive-substrate exploration. It should read as a sequence of
research math: starting hypothesis, objective, exact algorithmic change, measured result, interpretation, caveats, and
next experiment.

Research question:

```text
Can successor-feature structure provide useful teacherless exploration pressure in large sparse or spatially distributed
tasks, without collapsing into generic movement, noop loops, or noise-TV curiosity?
```

Maintenance rule:

- append dated entries instead of rewriting history
- keep equations text-based, not LaTeX
- for each new approach, state the exact objective and the baseline it changes
- put the result in this document, not only in the PR body
- distinguish behavior improvements from task-solve improvements
- use the `tr.research-timeline-doc` skill when updating this file or creating sibling research docs

Primary source PRs:

- [#10030](https://github.com/Metta-AI/metta/pull/10030), created 2026-03-24: introduces CognitiveSubstrate and POPGym
  context
- [#10447](https://github.com/Metta-AI/metta/pull/10447), created 2026-03-30: adds CoGames cognitive-substrate
  diagnostics
- [#10516](https://github.com/Metta-AI/metta/pull/10516), created 2026-03-31: first positive CoGames exploration result
- [#10990](https://github.com/Metta-AI/metta/pull/10990), created 2026-04-07: action-conditioned successor prediction

## 2026-03-24 - Starting Point: CognitiveSubstrate

Source: PR [#10030](https://github.com/Metta-AI/metta/pull/10030).

### Starting Hypothesis

The starting hypothesis was that a shared recurrent substrate with specialized semantic branches can learn reusable
structure beyond a plain PPO policy:

- an acting branch for policy/value learning
- a predictive branch for short-horizon action-conditioned world modeling
- a successor branch for long-horizon future-feature prediction
- an intrinsic reward derived from successor geometry

The intended exploration mechanism was not raw observation novelty. It was novelty in a learned long-horizon successor
representation.

### Architecture Math

The multiscale substrate produces three semantic states at timestep `t`:

```text
rl_state_t
pred_state_t
sf_state_t
```

The acting branch uses the RL split:

```text
pi_t = actor(rl_state_t)
V_t = value_head(rl_state_t)
```

This is still the transfer gap noted in the roadmap: the value estimate is not yet forced through successor features.
The future SF critic direction would replace or augment this with:

```text
V_sf_t = f(psi_t)
```

or the canonical successor-feature form:

```text
r_hat_t = w^T phi_t
V_hat_t = w^T psi_t
```

The prediction branch builds the world-model latent from the predictive split:

```text
z_t = latent_proj(layer_norm(pred_state_t))
```

It rolls this latent forward over horizon `H` with action conditioning:

```text
z_hat_t^0 = z_t
z_hat_t^k = z_hat_t^(k-1) + transition(concat(z_hat_t^(k-1), embed(a_(t+k-1))))
for k in 1..H
```

The prediction loss averages over valid future horizons:

```text
L_pred =
  mean over k in 1..H of valid_t,k * (
    latent_coef * mse(normalize(z_hat_(t+k)), normalize(stopgrad(z_(t+k))))
    + reward_coef * mse(r_hat_(t+k), r_ext_(t+k-1))
    + value_coef * mse(v_hat_(t+k), V_target_(t+k))
    + policy_coef * kl(pi_target_(t+k), pi_hat_(t+k))
  )
```

The important point for exploration is that the prediction branch defines `z_t`, and `z_t` defines the feature basis
used by the successor branch.

The successor branch maps the prediction latent into immediate features:

```text
phi_t = phi_head(z_t)
reward_pred_t = reward_head(phi_t)
```

It maps the successor split into a long-horizon successor estimate:

```text
psi_t = psi_head(sf_state_t)
h_t = h_head(sf_state_t)
```

The theoretical successor target is:

```text
psi_t ~= phi_t + gamma * phi_(t+1) + gamma^2 * phi_(t+2) + ...
```

The one-step TD intuition is:

```text
target_psi_t = phi_t + gamma * psi_(t+1)
```

In code this is trained through DiffHorde/GTD machinery:

```text
L_td = GTD_loss(psi_t, h_t, cumulant=phi_t)
```

The successor branch also reconstructs extrinsic reward:

```text
L_reward = mse(reward_pred_t, r_ext_t)
```

Motivation for reward reconstruction:

```text
If phi_t is the cumulant that psi_t accumulates, then tying phi_t to reward prediction keeps the successor basis
partly reward-relevant instead of letting it become arbitrary geometry.
```

The starting successor loss was:

```text
L_successor = L_td + reward_coef * L_reward
```

### Starting Exploration Objective

The original exploration reward was:

```text
r_train_t = r_ext_t + r_int_t
```

with:

```text
r_int_t = count_psi_t + delta_psi_t
```

where:

```text
count_psi_t =
  beta_count / (epsilon + sum_abs(psi_t))
```

and:

```text
delta_psi_t =
  beta_delta * clip(sum((psi_t - psi_(t-1))^2), 0, delta_clip) * valid_prev
```

Interpretation:

- `count_psi_t` is a count-style bonus over the successor representation
- `delta_psi_t` rewards temporal change in successor features
- the objective asks whether the agent is moving through states with changing or low-mass long-horizon successor
  structure

Known weakness from the start:

```text
delta_psi_t asks: did psi change?
```

It does not ask:

```text
given the action the agent chose, was the resulting next successor state surprising?
```

This distinction becomes the main later improvement.

### Starting Result Context

POPGym was the first broad substrate evaluation harness, not the main exploration benchmark.

The best historical full POPGym result in PR #10030 was:

```text
variant: cognitive_substrate_popgym_no_intrinsic
supported envs: 36
unsupported envs: 6
failed envs: 0
mean return delta improvement over baseline: +0.01945
```

Interpretation:

- the substrate could improve some memory/control settings
- intrinsic reward was not universally helpful
- exploration claims needed exploration-specific diagnostics rather than POPGym aggregate return

## 2026-03-30 - Diagnostic Suite: Make Exploration Measurable

Source: PR [#10447](https://github.com/Metta-AI/metta/pull/10447).

### Exact Change

This added CoGames cognitive-substrate diagnostics for:

- memory
- exploration
- planning

The exploration diagnostic suite introduced sparse terminal maze search:

- `exploration_sparse_search_easy`
- `exploration_sparse_search_medium`
- `exploration_sparse_search_hard`

Task structure:

- one agent
- random maze
- sparse terminal success on reaching the goal hub
- increasing horizon and map size by difficulty

Primary metrics:

- `success`
- `steps_to_goal`
- `timeout`
- `cell.visited`
- `cell.unique_visited`
- `cell.max_distance_from_spawn`
- `coverage_efficiency = unique cells / path steps`

### Motivation

The starting architecture needed a diagnostic that separated:

```text
better exploration behavior
```

from:

```text
better final task reward
```

For early sparse-search agents, solve rate stayed near zero. The useful signal was therefore coverage and frontier
depth.

### Result

No algorithmic exploration result was claimed in this PR. Its contribution was measurement: a reproducible diagnostic
surface where later substrate variants could be compared against PPO and ablations.

## 2026-03-31 - First Positive Exploration Result: Count(psi) + Delta(psi)

Source: PR [#10516](https://github.com/Metta-AI/metta/pull/10516).

### Exact Change

This PR made the diagnostic trustworthy and then evaluated the starting exploration objective.

Engineering fixes that mattered for research validity:

- substrate losses actually ran on the active trajectory-isolation slice
- predictive and successor boxes were instantiated only when enabled, so ablations were valid
- true coverage metrics were added beside the legacy `cell.visited` proxy

Algorithm under test:

```text
r_int_t =
  beta_count / (epsilon + sum_abs(psi_t))
  + beta_delta * clip(sum((psi_t - psi_(t-1))^2), 0, delta_clip) * valid_prev
```

Comparison:

- `default_policy`: PPO/default architecture
- `cognitive_substrate`: prediction branch, successor branch, and `count(psi) + delta(psi)`
- `no_intrinsic`: same substrate auxiliary losses, intrinsic reward disabled
- `no_successor`: successor branch and intrinsic reward disabled
- `inner_steps_1`: substrate with one inner step and periods `[1, 1]`

### Protocol

```text
category: exploration
training seeds per comparator: 5
eval env seeds per trained checkpoint: 10
budget: 24 epochs / 100,663,296 steps per run
uncertainty: mean +/- SEM across the 5 training-seed means
```

### Result Summary

The full `cognitive_substrate` improved coverage over `default_policy` on easy, medium, and hard maps.

The hard-map behavioral delta versus PPO was:

```text
cell.visited: +19913.2
unique cells: +15.96
max distance: +6.78
coverage efficiency: +0.0178
success: unchanged at 0.000
```

So this was a positive exploration-behavior result, not a solve-rate result.

### exploration_sparse_search_easy

| Comparator            |           Success |     Steps to Goal |           Timeout |       Cell.visited |     Unique cells |         Max dist |        Coverage eff |
| --------------------- | ----------------: | ----------------: | ----------------: | -----------------: | ---------------: | ---------------: | ------------------: |
| `default_policy`      | `0.040 +/- 0.040` | `186.80 +/- 5.20` | `0.960 +/- 0.040` | `5851.3 +/- 484.8` |  `9.98 +/- 1.92` |  `7.10 +/- 1.73` | `0.0645 +/- 0.0224` |
| `cognitive_substrate` | `0.040 +/- 0.040` | `187.76 +/- 4.24` | `0.960 +/- 0.040` | `7251.9 +/- 254.9` | `16.18 +/- 1.16` | `10.04 +/- 1.06` | `0.0920 +/- 0.0134` |
| `no_intrinsic`        | `0.020 +/- 0.020` | `189.34 +/- 2.66` | `0.980 +/- 0.020` | `6291.0 +/- 426.4` | `13.88 +/- 1.78` |  `9.80 +/- 1.74` | `0.0781 +/- 0.0144` |
| `no_successor`        | `0.000 +/- 0.000` | `192.00 +/- 0.00` | `1.000 +/- 0.000` | `6210.8 +/- 719.5` | `13.20 +/- 2.30` |  `9.08 +/- 1.67` | `0.0684 +/- 0.0119` |
| `inner_steps_1`       | `0.000 +/- 0.000` | `192.00 +/- 0.00` | `1.000 +/- 0.000` | `7419.6 +/- 144.3` | `15.24 +/- 0.46` |  `9.12 +/- 0.47` | `0.0790 +/- 0.0024` |

### exploration_sparse_search_medium

| Comparator            |           Success |     Steps to Goal |           Timeout |         Cell.visited |     Unique cells |         Max dist |        Coverage eff |
| --------------------- | ----------------: | ----------------: | ----------------: | -------------------: | ---------------: | ---------------: | ------------------: |
| `default_policy`      | `0.000 +/- 0.000` | `448.00 +/- 0.00` | `1.000 +/- 0.000` | `15185.7 +/- 1325.3` | `13.94 +/- 3.50` |  `9.10 +/- 2.51` | `0.0310 +/- 0.0078` |
| `cognitive_substrate` | `0.000 +/- 0.000` | `448.00 +/- 0.00` | `1.000 +/- 0.000` | `22997.8 +/- 1323.3` | `24.44 +/- 1.51` | `13.76 +/- 0.77` | `0.0544 +/- 0.0034` |
| `no_intrinsic`        | `0.000 +/- 0.000` | `448.00 +/- 0.00` | `1.000 +/- 0.000` | `17962.5 +/- 1320.5` | `20.02 +/- 2.32` | `13.40 +/- 1.80` | `0.0446 +/- 0.0052` |
| `no_successor`        | `0.000 +/- 0.000` | `448.00 +/- 0.00` | `1.000 +/- 0.000` | `18239.8 +/- 2870.4` | `20.28 +/- 4.37` | `12.74 +/- 2.57` | `0.0452 +/- 0.0097` |
| `inner_steps_1`       | `0.020 +/- 0.020` | `442.10 +/- 5.90` | `0.980 +/- 0.020` |  `23097.5 +/- 830.8` | `25.20 +/- 1.52` | `14.64 +/- 1.24` | `0.0606 +/- 0.0074` |

### exploration_sparse_search_hard

| Comparator            |           Success |     Steps to Goal |           Timeout |         Cell.visited |     Unique cells |         Max dist |        Coverage eff |
| --------------------- | ----------------: | ----------------: | ----------------: | -------------------: | ---------------: | ---------------: | ------------------: |
| `default_policy`      | `0.000 +/- 0.000` | `896.00 +/- 0.00` | `1.000 +/- 0.000` | `36964.8 +/- 4627.9` | `19.54 +/- 4.99` | `12.10 +/- 3.53` | `0.0218 +/- 0.0056` |
| `cognitive_substrate` | `0.000 +/- 0.000` | `896.00 +/- 0.00` | `1.000 +/- 0.000` | `56878.0 +/- 4964.6` | `35.50 +/- 3.61` | `18.88 +/- 1.94` | `0.0396 +/- 0.0040` |
| `no_intrinsic`        | `0.000 +/- 0.000` | `896.00 +/- 0.00` | `1.000 +/- 0.000` | `46186.9 +/- 5218.2` | `29.04 +/- 5.16` | `19.00 +/- 3.21` | `0.0324 +/- 0.0058` |
| `no_successor`        | `0.000 +/- 0.000` | `896.00 +/- 0.00` | `1.000 +/- 0.000` | `47399.5 +/- 7312.2` | `27.72 +/- 5.82` | `15.74 +/- 3.14` | `0.0309 +/- 0.0065` |
| `inner_steps_1`       | `0.000 +/- 0.000` | `896.00 +/- 0.00` | `1.000 +/- 0.000` | `62156.0 +/- 3517.6` | `39.78 +/- 3.28` | `20.44 +/- 2.10` | `0.0443 +/- 0.0037` |

### Interpretation

Established:

- successor-structured substrate improved coverage over PPO
- intrinsic reward mattered, because `no_intrinsic` regressed relative to full substrate on medium and hard
- the successor branch mattered, because `no_successor` was below full substrate on coverage efficiency

Not established:

- sparse-search solve-rate improvement
- whether `delta(psi)` was the right intrinsic term
- whether higher coverage was useful CoGsGuard/Four Score exploration rather than generic wandering

Open issue created by this result:

```text
If delta(psi) only rewards successor-state change, then it can reward movement or representation drift without proving
that the action produced a meaningful, learnable transition.
```

## 2026-04-07 - Improvement: Action-Conditioned Successor Prediction Error

Source: PR [#10990](https://github.com/Metta-AI/metta/pull/10990).

### Exact Change

The change was to keep the `count(psi)` term and replace raw successor change with action-conditioned successor
prediction error.

Baseline intrinsic:

```text
r_int_t =
  beta_count / (epsilon + sum_abs(psi_t))
  + beta_delta * clip(sum((psi_t - psi_(t-1))^2), 0, delta_clip) * valid_prev
```

New successor predictor:

```text
psi_hat_(t+1 | t) =
  next_psi_head(concat(sf_state_t, action_embedding(a_t)))
```

New successor-prediction loss:

```text
L_spe =
  mean over valid transitions of
  squared_error(normalize(psi_hat_(t+1 | t)), normalize(stopgrad(psi_(t+1))))
```

Updated successor loss:

```text
L_successor_total =
  L_td
  + reward_coef * L_reward
  + successor_prediction_coef * L_spe
```

New intrinsic candidate:

```text
r_int_t =
  beta_count / (epsilon + sum_abs(psi_t))
  + beta_spe * clip(
      squared_error(normalize(psi_t), normalize(psi_hat_(t | t-1))),
      0,
      spe_clip
    ) * valid_pred
```

Confirmed benchmark setting:

```text
beta_delta = 0
beta_successor_prediction > 0
```

### Motivation

The old term asks:

```text
did psi change?
```

The new term asks:

```text
given the previous successor state and the chosen action, was the next psi hard to predict?
```

This moves the intrinsic reward from raw successor-state movement toward action-conditioned transition surprise in
successor space. That is a better match for exploration because the reward is tied to the agent's action, not only to
state drift.

### Protocol

```text
mission: exploration_sparse_search_hard
train steps: 100M
training seeds: 5
eval seeds per checkpoint: 10
uncertainty: mean +/- SEM over training-seed means
```

Comparison:

- `currentb`: `count(psi) + delta(psi)`
- `countplusspe`: `count(psi) + successor prediction error`, with `beta_delta = 0`

### Result

| Variant                   |         Success |   Steps to Goal |         Timeout |           Cell.visited |     Unique cells |     Max distance |    Coverage efficiency |
| ------------------------- | --------------: | --------------: | --------------: | ---------------------: | ---------------: | ---------------: | ---------------------: |
| `currentb`                | `0.00 +/- 0.00` | `896.0 +/- 0.0` | `1.00 +/- 0.00` | `54294.62 +/- 5786.72` | `32.74 +/- 4.41` | `18.06 +/- 2.76` |  `0.03650 +/- 0.00491` |
| `countplusspe`            | `0.00 +/- 0.00` | `896.0 +/- 0.0` | `1.00 +/- 0.00` | `59268.92 +/- 5763.15` | `37.92 +/- 4.48` | `20.06 +/- 2.75` |  `0.04227 +/- 0.00499` |
| `countplusspe - currentb` | `0.00 +/- 0.00` |   `0.0 +/- 0.0` | `0.00 +/- 0.00` | `+4974.30 +/- 1350.76` | `+5.18 +/- 0.98` | `+2.00 +/- 1.17` | `+0.00577 +/- 0.00110` |

### Interpretation

Established:

- action-conditioned successor prediction error improved hard sparse-search coverage over raw `delta(psi)`
- the effect was consistent across coverage proxies: visited cells, unique cells, distance, and coverage efficiency
- the result directly addresses the earlier failure mode where the bonus only asked whether `psi` changed

Not established:

- solve-rate improvement, because success stayed at `0.00 +/- 0.00`
- whether the added surprise is robust to stochastic distractors
- whether improved sparse-search coverage transfers to useful Four Score chain discovery

Current best exploration objective as of 2026-04-14:

```text
r_int_t = count_psi_t + spe_t
```

where:

```text
count_psi_t =
  beta_count / (epsilon + sum_abs(psi_t))
```

and:

```text
spe_t =
  beta_spe * clip(
    squared_error(normalize(psi_t), normalize(psi_hat_(t | t-1))),
    0,
    spe_clip
  ) * valid_pred
```

## Open Caveat: Noise-TV

The current `count(psi) + successor prediction error` objective is better than raw `delta(psi)`, but it can still fail
on irreducible stochasticity.

Failure mode:

```text
If part of the environment is irreducibly stochastic, the predictor can remain wrong forever.
Raw prediction error can then reward staring at unpredictability rather than learning controllable structure.
```

Preferred hardening path:

1. Successor-predictor disagreement
   - train multiple next-`psi` predictors
   - reward epistemic disagreement rather than realized error
   - disagreement should shrink when the transition is learnable
2. Controllability gating
   - estimate whether different actions materially change predicted future successor structure
   - downweight curiosity where action has little effect
3. Learning-progress variants
   - reward reduction in successor prediction error over time
   - prefer reducible uncertainty over absolute surprise

The next noise-TV experiment should add a controlled stochastic distractor diagnostic and compare:

```text
count(psi) + raw SPE
count(psi) + predictor disagreement
count(psi) + controllability-gated SPE
count(psi) + learning-progress SPE
```

## Current Research State

Established:

- CoGames exploration diagnostics exist and report true coverage metrics
- cognitive substrate improves coverage over PPO on sparse maze exploration diagnostics
- intrinsic reward matters for the exploration diagnostic
- successor prediction error improves hard exploration coverage over raw `delta(psi)`

Not established:

- solve-rate improvement on sparse maze search
- Four Score improvement
- CoGsGuard chain-discovery improvement
- immunity to noise-TV behavior
- transfer value from the exploration-trained successor representation

## Next Exploration Experiments

Recommended order:

1. Four Score teacherless gate
   - compare PPO, current substrate, and `count(psi) + successor prediction error`
   - focus on early chain discovery, resource flow, frontier depth, and `aligned.junction.held.avg`
2. CoGsGuard / Machina1 compatibility gate
   - verify that the intrinsic improves useful discovery, not only raw coverage
3. Noise-TV probe
   - add a controlled stochastic distractor diagnostic
   - test raw successor prediction error against disagreement or learning-progress variants
4. Transfer probe
   - test whether exploration-trained `psi` accelerates reward/layout transfer once the SF critic is available

## Timeline Entry Template

Every future exploration PR should append a dated entry in this shape:

```text
## YYYY-MM-DD - <Research Step>: <Approach Name>

Source:
- PR:
- branch:
- run ids:

Starting point:
- previous best approach:
- previous failure mode:

Exact change:
- objective before:
- objective after:
- tensors changed:
- losses changed:
- intrinsic reward changed:

Equations:
- text equations for targets, losses, intrinsic reward, and masks

Protocol:
- task / recipe:
- policy variants:
- train steps:
- train seeds:
- eval seeds:
- checkpoint selection:
- uncertainty definition:

Results:
- table with primary metrics
- effect size against the relevant baseline

Interpretation:
- what changed
- what did not change
- what mechanism the result supports or rejects

Caveats:
- confounds
- missing controls
- proxy metrics

Decision:
- promote / reject / rerun / ablate

Next discriminating experiment:
- smallest run that would reduce the main uncertainty
```
