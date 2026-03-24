#pragma once

#include "planky_obs.cuh"
#include "planky_nav.cuh"

// ---------------------------------------------------------------------------
// Goal result: action or "skip this goal" (-1)
// ---------------------------------------------------------------------------
#define GOAL_SKIP -1

// ---------------------------------------------------------------------------
// Survive
// ---------------------------------------------------------------------------

__device__ bool planky_survive_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int hp_threshold
) {
    if (planky_in_safe_zone(s)) return true;

    int16_t safe_mx, safe_my;
    if (!planky_find_nearest_safe_zone(s, &safe_mx, &safe_my)) {
        return sf->inv_hp > 20;
    }

    int dist = manhattan(to_wx(safe_mx, s->map_w), to_wy(safe_my, s->map_h), (int)s->pos_x, (int)s->pos_y);
    int steps_to_safety = dist - JUNCTION_AOE_RANGE;
    if (steps_to_safety < 0) steps_to_safety = 0;
    int hp_needed = steps_to_safety + HP_SAFETY_MARGIN;
    return sf->inv_hp > hp_needed;
}

__device__ int planky_survive_execute(PlankyAgentState* s, int agent_id) {
    int16_t safe_mx, safe_my;
    if (!planky_find_nearest_safe_zone(s, &safe_mx, &safe_my)) {
        return planky_explore(s, agent_id);
    }
    return planky_get_action(s, safe_mx, safe_my, true);
}

// ---------------------------------------------------------------------------
// Emergency Mine
// ---------------------------------------------------------------------------

__device__ bool planky_emergency_mine_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    if (sf->inv_heart > 0) return true;
    if (sf->inv_miner <= 0) return true;  // no miner gear

    int resources[NUM_RESOURCES] = {
        sf->team_carbon, sf->team_oxygen, sf->team_germanium, sf->team_silicon
    };
    int min_res = resources[0];
    for (int i = 1; i < NUM_RESOURCES; i++) {
        if (resources[i] < min_res) min_res = resources[i];
    }

    PlankyBlackboard* bb = &s->bb;
    if (bb->emergency_mine_active) {
        bool all_recovered = true;
        for (int i = 0; i < NUM_RESOURCES; i++) {
            if (resources[i] <= EMERGENCY_RECOVERY) {
                all_recovered = false;
                break;
            }
        }
        if (all_recovered) {
            bb->emergency_mine_active = 0;
            return true;
        }
        return false;
    } else {
        if (min_res < EMERGENCY_CRITICAL_LOW) {
            bb->emergency_mine_active = 1;
            return false;
        }
        return true;
    }
}

__device__ int planky_emergency_mine_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    // Find lowest team resource
    int amounts[NUM_RESOURCES] = {
        sf->team_carbon, sf->team_oxygen, sf->team_germanium, sf->team_silicon
    };
    int lowest_idx = 0;
    for (int i = 1; i < NUM_RESOURCES; i++) {
        if (amounts[i] < amounts[lowest_idx]) lowest_idx = i;
    }

    // Find extractor for lowest resource
    int16_t ext_mx, ext_my;
    bool found = planky_find_extractor(s, lowest_idx, s->step_in_episode, &ext_mx, &ext_my);

    // Try any resource extractor if preferred not found
    if (!found) {
        for (int r = 0; r < NUM_RESOURCES; r++) {
            if (r == lowest_idx) continue;
            found = planky_find_extractor(s, r, s->step_in_episode, &ext_mx, &ext_my);
            if (found) break;
        }
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    if (found && manhattan(pmx, pmy, ext_mx, ext_my) <= 1) {
        PlankyBlackboard* bb = &s->bb;
        int cargo = planky_cargo_total(sf);
        bool cargo_increased = (bb->emg_last_cargo >= 0) && (cargo > bb->emg_last_cargo);
        bb->emg_last_cargo = (int16_t)cargo;
        if (cargo_increased && cargo < planky_cargo_capacity(sf)) {
            return planky_move_toward(pmx, pmy, ext_mx, ext_my);
        }
    }

    // If have cargo, deposit (no failure filter — matches Nim's findDeposit)
    if (planky_cargo_total(sf) > 0) {
        int16_t dep_mx, dep_my;
        if (planky_find_depot(s, s->step_in_episode, false, &dep_mx, &dep_my)) {
            int dist = manhattan(pmx, pmy, dep_mx, dep_my);
            if (dist <= 1) {
                return planky_move_toward(pmx, pmy, dep_mx, dep_my);
            }
            return planky_get_action(s, dep_mx, dep_my, true);
        }
    }

    // Navigate to extractor
    if (found) {
        if (manhattan(pmx, pmy, ext_mx, ext_my) <= 1) {
            return planky_move_toward(pmx, pmy, ext_mx, ext_my);
        }
        return planky_get_action(s, ext_mx, ext_my, true);
    }

    return planky_explore(s, agent_id);
}

// ---------------------------------------------------------------------------
// Get Gear (generic for all roles)
// ---------------------------------------------------------------------------

struct GearCost {
    int c, o, g, s;
    int reserve;
    int min_step;
};

__device__ GearCost planky_gear_cost(int role) {
    GearCost gc = {};
    switch (role) {
        case ROLE_MINER:
            gc.c = 1; gc.o = 1; gc.g = 3; gc.s = 1; gc.reserve = 0; gc.min_step = 0;
            break;
        case ROLE_SCOUT:
            gc.c = 1; gc.o = 1; gc.g = 1; gc.s = 3; gc.reserve = 1; gc.min_step = 0;
            break;
        case ROLE_ALIGNER:
            gc.c = 3; gc.o = 1; gc.g = 1; gc.s = 1; gc.reserve = 1; gc.min_step = 25;
            break;
        case ROLE_SCRAMBLER:
            gc.c = 1; gc.o = 3; gc.g = 1; gc.s = 1; gc.reserve = 1; gc.min_step = 25;
            break;
    }
    return gc;
}

__device__ bool planky_gear_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int role
) {
    if (planky_has_gear(sf, role)) {
        s->bb.gear_total_attempts = 0;
        s->bb.gear_bump_count = 0;
        return true;
    }

    GearCost gc = planky_gear_cost(role);

    if (gc.min_step > 0 && s->step_in_episode < gc.min_step) return true;

    // Check giveup cooldown
    if (s->step_in_episode - s->bb.gear_giveup_step < GEAR_RETRY_INTERVAL) return true;

    // Check if team can afford
    if (sf->team_carbon < gc.c + gc.reserve ||
        sf->team_oxygen < gc.o + gc.reserve ||
        sf->team_germanium < gc.g + gc.reserve ||
        sf->team_silicon < gc.s + gc.reserve) {
        return true;
    }

    return false;
}

__device__ int planky_gear_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int role, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;

    bb->gear_total_attempts++;
    if (bb->gear_total_attempts > GEAR_MAX_TOTAL_ATTEMPTS) {
        bb->gear_giveup_step = s->step_in_episode;
        bb->gear_total_attempts = 0;
        bb->gear_bump_count = 0;
        return GOAL_SKIP;
    }

    // Find gear station (matches Nim: findNearest with alignment=alCogs)
    int16_t station_tag = planky_gear_station_tag(role);
    int16_t st_mx, st_my;
    bool found = planky_find_nearest_special(
        s, station_tag, /*alignment_filter=*/1/*cogs*/,
        false/*skip_depleted*/, false/*skip_zero_inv*/,
        false/*skip_recently_failed_mine*/, 0, &st_mx, &st_my);

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    if (!found) {
        // Navigate toward spawn area + 5 south
        int16_t area_mx = to_mx(0, s->map_w);
        int16_t area_my = to_my(5, s->map_h);
        if (manhattan(pmx, pmy, area_mx, area_my) > 2) {
            return planky_get_action(s, area_mx, area_my, true);
        }
        return planky_explore(s, agent_id);
    }

    int dist = manhattan(pmx, pmy, st_mx, st_my);

    int last_dist = bb->gear_last_dist;
    bb->gear_last_dist = (int16_t)dist;

    if (dist <= 1) {
        bb->gear_bump_count++;
        if (bb->gear_bump_count > GEAR_MAX_BUMPS) {
            bb->gear_bump_count = 0;
            planky_nav_clear_cache(s);
            return planky_explore(s, agent_id);
        }
        return planky_move_toward(pmx, pmy, st_mx, st_my);
    }

    bb->gear_bump_count = 0;
    if (dist >= last_dist && bb->gear_total_attempts > 10) {
        planky_nav_clear_cache(s);
    }
    return planky_get_action(s, st_mx, st_my, true);
}

// ---------------------------------------------------------------------------
// ExploreHub (miner: visit hub corners)
// ---------------------------------------------------------------------------

__device__ bool planky_explore_hub_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    int found = 0;
    for (int i = 0; i < s->num_specials; i++) {
        int8_t tag = s->map[s->specials[i].my * s->map_w + s->specials[i].mx].tag;
        if (tag == d_planky_cfg.tag_carbon_ext) found |= 1;
        if (tag == d_planky_cfg.tag_oxygen_ext) found |= 2;
        if (tag == d_planky_cfg.tag_germanium_ext) found |= 4;
        if (tag == d_planky_cfg.tag_silicon_ext) found |= 8;
    }
    if (found == 0xF) return true;
    if (s->step_in_episode > 15) return true;
    return false;
}

__device__ int planky_explore_hub_execute(
    PlankyAgentState* s, int agent_id
) {
    // 4 corners around spawn — (x, y) = (dc, dr) to match Nim's (dr, dc) tuples
    const int offsets[4][2] = {{-5, -5}, {5, -5}, {5, 5}, {-5, 5}};
    PlankyBlackboard* bb = &s->bb;

    if (bb->hub_corner_idx < 0) {
        bb->hub_corner_idx = (int8_t)(agent_id % 4);
    }

    int ci = bb->hub_corner_idx;
    int16_t tgt_mx = to_mx(offsets[ci][0], s->map_w);
    int16_t tgt_my = to_my(offsets[ci][1], s->map_h);

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    if (manhattan(pmx, pmy, tgt_mx, tgt_my) <= 2) {
        ci = (ci + 1) % 4;
        bb->hub_corner_idx = (int8_t)ci;
        tgt_mx = to_mx(offsets[ci][0], s->map_w);
        tgt_my = to_my(offsets[ci][1], s->map_h);
    }

    return planky_get_action(s, tgt_mx, tgt_my, true);
}

// ---------------------------------------------------------------------------
// PickResource (miner: select bottleneck resource)
// ---------------------------------------------------------------------------

__device__ bool planky_pick_resource_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    PlankyBlackboard* bb = &s->bb;

    if (planky_team_sufficient(sf) && planky_cargo_total(sf) == 0) {
        return true;
    }

    if (bb->target_resource < 0) return false;

    // Critical re-evaluation: any resource < 20 and not currently targeting it
    int amounts[NUM_RESOURCES] = {
        sf->team_carbon, sf->team_oxygen, sf->team_germanium, sf->team_silicon
    };
    int lowest_critical = -1;
    int lowest_critical_amt = 9999;
    bool target_is_critical = false;
    for (int r = 0; r < NUM_RESOURCES; r++) {
        if (amounts[r] < PICK_CRITICAL_THRESHOLD) {
            if (r == bb->target_resource) target_is_critical = true;
            if (amounts[r] < lowest_critical_amt) {
                lowest_critical_amt = amounts[r];
                lowest_critical = r;
            }
        }
    }
    if (lowest_critical >= 0 && !target_is_critical) {
        bb->target_resource = -1;
        bb->bottleneck_target = (int8_t)lowest_critical;
        return false;
    }

    // Bottleneck switching
    int total = amounts[0] + amounts[1] + amounts[2] + amounts[3];
    int mean4 = total;  // mean*4 to avoid float
    if (mean4 >= 30 * 4) {
        int target_amt4 = amounts[bb->target_resource] * 4;
        // above mean by 20%: target_amt > mean * 1.2 → target_amt*4 > total * 1.2
        // Use integer: target_amt4 * 5 > total * 6
        if (target_amt4 * 5 > total * 6) {
            // Find lowest below 10% of mean: amt < mean * 0.9 → amt*4 < total * 0.9
            // → amt*40 < total * 9
            int lowest_b = -1;
            int lowest_b_amt = 9999;
            for (int r = 0; r < NUM_RESOURCES; r++) {
                if (amounts[r] * 40 < total * 9) {
                    if (amounts[r] < lowest_b_amt) {
                        lowest_b_amt = amounts[r];
                        lowest_b = r;
                    }
                }
            }
            if (lowest_b >= 0) {
                bb->bottleneck_target = (int8_t)lowest_b;
                bb->target_resource = -1;
                return false;
            }
        }
    }

    // Periodic re-evaluation
    if (s->step_in_episode - bb->target_resource_step >= PICK_REEVALUATE_INTERVAL) {
        bb->target_resource = -1;
        return false;
    }

    return true;
}

__device__ int planky_pick_resource_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    PlankyBlackboard* bb = &s->bb;

    if (bb->bottleneck_target >= 0) {
        bb->target_resource = bb->bottleneck_target;
        bb->bottleneck_target = -1;
        bb->target_resource_step = s->step_in_episode;
        return GOAL_SKIP;
    }

    // Find resources with usable extractors
    int amounts[NUM_RESOURCES] = {
        sf->team_carbon, sf->team_oxygen, sf->team_germanium, sf->team_silicon
    };
    int available[NUM_RESOURCES];
    int num_available = 0;
    for (int r = 0; r < NUM_RESOURCES; r++) {
        int16_t emx, emy;
        if (planky_find_extractor(s, r, s->step_in_episode, &emx, &emy)) {
            available[num_available++] = r;
        }
    }

    if (num_available == 0) {
        bb->target_resource = RES_CARBON;
        bb->target_resource_step = s->step_in_episode;
        return GOAL_SKIP;
    }

    // Pick lowest below sufficient threshold; else lowest overall
    int best = available[0];
    for (int i = 1; i < num_available; i++) {
        if (amounts[available[i]] < amounts[best]) {
            best = available[i];
        }
    }
    // Prefer below-threshold resources
    int best_below = -1;
    for (int i = 0; i < num_available; i++) {
        if (amounts[available[i]] < TEAM_SUFFICIENT) {
            if (best_below < 0 || amounts[available[i]] < amounts[best_below]) {
                best_below = available[i];
            }
        }
    }
    bb->target_resource = (int8_t)((best_below >= 0) ? best_below : best);
    bb->target_resource_step = s->step_in_episode;
    return GOAL_SKIP;
}

// ---------------------------------------------------------------------------
// DepositCargo (miner: deposit at hub/cogs junction)
// ---------------------------------------------------------------------------

__device__ bool planky_deposit_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    PlankyBlackboard* bb = &s->bb;
    int cargo = planky_cargo_total(sf);

    if (cargo == 0) {
        bb->depositing = 0;
        bb->deposit_last_cargo = 0;
        return true;
    }

    if (bb->depositing) return false;

    if (cargo >= planky_cargo_capacity(sf)) {
        bb->depositing = 1;
        return false;
    }

    int last_cargo = bb->deposit_last_cargo;
    bool cargo_increased = cargo > last_cargo;
    bb->deposit_last_cargo = (int16_t)cargo;
    if (cargo_increased) return true;

    if (bb->at_extractor) {
        bb->depositing = 1;
        return false;
    }

    return true;
}

__device__ int planky_deposit_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;
    int cargo = planky_cargo_total(sf);
    if (cargo == 0) {
        bb->depositing = 0;
        bb->deposit_last_cargo = 0;
        return GOAL_SKIP;
    }

    int prev_cargo = bb->prev_deposit_cargo;
    bb->prev_deposit_cargo = (int16_t)cargo;

    int16_t dep_mx, dep_my;
    if (!planky_find_depot(s, s->step_in_episode, true, &dep_mx, &dep_my)) {
        return planky_explore(s, agent_id);
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    int dist = manhattan(pmx, pmy, dep_mx, dep_my);

    if (dist <= 1) {
        PlankySpecialCell* sc = planky_find_special(s, dep_mx, dep_my);
        if (sc) {
            if (cargo < prev_cargo) {
                sc->deposit_attempts = 0;
            } else {
                sc->deposit_attempts++;
                if (sc->deposit_attempts > DEPOSIT_MAX_ATTEMPTS) {
                    sc->deposit_failed_step = s->step_in_episode;
                    sc->deposit_attempts = 0;
                    return planky_explore(s, agent_id);
                }
            }
        }
        return planky_move_toward(pmx, pmy, dep_mx, dep_my);
    }

    // Reset deposit attempts when moving
    return planky_get_action(s, dep_mx, dep_my, true);
}

// ---------------------------------------------------------------------------
// MineResource (miner: mine at extractor)
// ---------------------------------------------------------------------------

__device__ bool planky_mine_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    if (planky_team_sufficient(sf) && planky_cargo_total(sf) == 0) return true;
    return false;
}

__device__ int planky_mine_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;
    int target_res = bb->target_resource;
    if (target_res < 0) target_res = RES_CARBON;

    int prev_cargo = bb->prev_cargo;
    int cargo = planky_cargo_total(sf);
    bb->prev_cargo = (int16_t)cargo;

    int16_t ext_mx, ext_my;
    bool found = planky_find_extractor(s, target_res, s->step_in_episode, &ext_mx, &ext_my);

    // Try any resource if preferred not found
    if (!found) {
        for (int r = 0; r < NUM_RESOURCES; r++) {
            if (r == target_res) continue;
            found = planky_find_extractor(s, r, s->step_in_episode, &ext_mx, &ext_my);
            if (found) {
                bb->target_resource = (int8_t)r;
                bb->target_resource_step = s->step_in_episode;
                break;
            }
        }
    }

    if (!found) {
        bb->target_resource = -1;
        return planky_explore(s, agent_id);
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    int dist = manhattan(pmx, pmy, ext_mx, ext_my);

    if (dist <= 1) {
        bb->at_extractor = 1;
        PlankySpecialCell* sc = planky_find_special(s, ext_mx, ext_my);
        if (sc) {
            if (cargo > prev_cargo) {
                sc->mine_attempts = 0;
            } else {
                sc->mine_attempts++;
                if (sc->mine_attempts > MINE_MAX_ATTEMPTS) {
                    sc->mine_failed_step = s->step_in_episode;
                    sc->mine_attempts = 0;
                    bb->target_resource = -1;
                    bb->at_extractor = 0;
                    return planky_explore(s, agent_id);
                }
            }
        }
        return planky_move_toward(pmx, pmy, ext_mx, ext_my);
    }

    bb->at_extractor = 0;
    return planky_get_action(s, ext_mx, ext_my, true);
}

// ---------------------------------------------------------------------------
// GetHearts (aligner/scrambler: get hearts from hub)
// ---------------------------------------------------------------------------

__device__ bool planky_get_hearts_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    PlankyBlackboard* bb = &s->bb;
    if (sf->inv_heart >= 1) {
        bb->heart_hub_bumps = 0;
        bb->heart_cooldown_until = 0;
        return true;
    }
    // Can't afford heart
    if (sf->team_carbon < 1 + HEART_RESERVE ||
        sf->team_oxygen < 1 + HEART_RESERVE ||
        sf->team_germanium < 1 + HEART_RESERVE ||
        sf->team_silicon < 1 + HEART_RESERVE) {
        return true;
    }
    // Cooldown
    if (s->step_in_episode < bb->heart_cooldown_until) return true;
    return false;
}

__device__ int planky_get_hearts_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;

    // Find nearest cogs-aligned hub (matches Nim: alignment=alCogs)
    int16_t hub_mx, hub_my;
    bool found = planky_find_nearest_cogs_hub(s, &hub_mx, &hub_my);

    if (!found) {
        return planky_explore(s, agent_id);
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    int dist = manhattan(pmx, pmy, hub_mx, hub_my);

    if (dist <= 1) {
        bb->heart_hub_bumps++;
        if (bb->heart_hub_bumps > HEART_MAX_HUB_BUMPS) {
            bb->heart_cooldown_until = s->step_in_episode + HEART_COOLDOWN_STEPS;
            bb->heart_hub_bumps = 0;
            return planky_explore(s, agent_id);
        }
        return planky_move_toward(pmx, pmy, hub_mx, hub_my);
    }

    bb->heart_hub_bumps = 0;
    return planky_get_action(s, hub_mx, hub_my, true);
}

// ---------------------------------------------------------------------------
// AlignJunction (aligner: align neutral junctions)
// Connectivity-based: only targets junctions connected to own hub network.
// ---------------------------------------------------------------------------

__device__ int planky_sq_dist(int16_t ax, int16_t ay, int16_t bx, int16_t by) {
    int dx = ax - bx;
    int dy = ay - by;
    return dx * dx + dy * dy;
}

// Find and cache the nearest cogs-aligned hub as the home hub anchor.
__device__ void planky_find_home_hub(PlankyAgentState* s) {
    PlankyBlackboard* bb = &s->bb;
    if (bb->has_home_hub) return;

    int best_dist = 9999;
    int16_t best_mx = -1, best_my = -1;

    // First pass: cogs-aligned hubs only
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_hub) continue;
        if (sc->alignment != 1) continue;  // cogs
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), s->pos_x, s->pos_y);
        if (dist < best_dist) {
            best_dist = dist;
            best_mx = sc->mx;
            best_my = sc->my;
        }
    }

    // Fallback: any hub
    if (best_mx < 0) {
        for (int i = 0; i < s->num_specials; i++) {
            const PlankySpecialCell* sc = &s->specials[i];
            if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_hub) continue;
            int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), s->pos_x, s->pos_y);
            if (dist < best_dist) {
                best_dist = dist;
                best_mx = sc->mx;
                best_my = sc->my;
            }
        }
    }

    if (best_mx >= 0) {
        bb->home_hub_mx = best_mx;
        bb->home_hub_my = best_my;
        bb->has_home_hub = 1;
    }
}

// Check if a position is reachable from the home hub through cogs junctions
// (flood-fill with squared Euclidean radius 15).
__device__ bool planky_is_connected_to_cogs_network(
    PlankyAgentState* s, int16_t target_mx, int16_t target_my
) {
    PlankyBlackboard* bb = &s->bb;
    if (!bb->has_home_hub) return true;  // no hub known, skip filter

    // Build connected network: start from home hub, expand through cogs junctions
    int16_t conn_mx[PLANKY_MAX_SPECIAL_CELLS + 1];
    int16_t conn_my[PLANKY_MAX_SPECIAL_CELLS + 1];
    int num_conn = 1;
    conn_mx[0] = bb->home_hub_mx;
    conn_my[0] = bb->home_hub_my;

    int16_t pend_mx[PLANKY_MAX_SPECIAL_CELLS];
    int16_t pend_my[PLANKY_MAX_SPECIAL_CELLS];
    int num_pend = 0;

    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_junction) continue;
        if (sc->alignment != 1) continue;  // cogs junctions only
        pend_mx[num_pend] = sc->mx;
        pend_my[num_pend] = sc->my;
        num_pend++;
    }

    // Iteratively connect pending nodes within radius of connected nodes
    bool changed = true;
    while (changed) {
        changed = false;
        int new_pend = 0;
        for (int i = 0; i < num_pend; i++) {
            bool joins = false;
            for (int j = 0; j < num_conn; j++) {
                if (planky_sq_dist(pend_mx[i], pend_my[i],
                                   conn_mx[j], conn_my[j]) <= ALIGN_CONNECTIVITY_RADIUS_SQ) {
                    joins = true;
                    break;
                }
            }
            if (joins) {
                conn_mx[num_conn] = pend_mx[i];
                conn_my[num_conn] = pend_my[i];
                num_conn++;
                changed = true;
            } else {
                pend_mx[new_pend] = pend_mx[i];
                pend_my[new_pend] = pend_my[i];
                new_pend++;
            }
        }
        num_pend = new_pend;
    }

    // Check if target is within radius of any connected node
    for (int i = 0; i < num_conn; i++) {
        if (planky_sq_dist(target_mx, target_my,
                           conn_mx[i], conn_my[i]) <= ALIGN_CONNECTIVITY_RADIUS_SQ) {
            return true;
        }
    }
    return false;
}

// Check if a specific cell is an alignable target (neutral junction, not failed, connected).
__device__ bool planky_is_alignable_target(
    PlankyAgentState* s, int16_t mx, int16_t my
) {
    if (!in_map(mx, my, s->map_w, s->map_h)) return false;
    if (s->map[my * s->map_w + mx].tag != d_planky_cfg.tag_junction) return false;
    PlankySpecialCell* sc = planky_find_special(s, mx, my);
    if (!sc) return false;
    if (sc->alignment != 0) return false;
    if (s->step_in_episode - sc->align_failed_step < ALIGN_COOLDOWN_STEPS) return false;
    if (!planky_is_connected_to_cogs_network(s, mx, my)) return false;
    return true;
}

// 8-spoke search pattern around home hub when no alignable junctions found.
__device__ int planky_align_search_action(PlankyAgentState* s, int agent_id) {
    PlankyBlackboard* bb = &s->bb;
    planky_find_home_hub(s);
    if (!bb->has_home_hub) {
        return planky_explore(s, agent_id);
    }

    // 8 offsets: 4 cardinal at radius 15, 4 diagonal at radius 7
    const int offsets[8][2] = {
        {0, -ALIGN_HUB_SEARCH_RADIUS},                                    // north
        {-ALIGN_HUB_SEARCH_RADIUS, 0},                                    // west
        {0, ALIGN_HUB_SEARCH_RADIUS},                                     // south
        {ALIGN_HUB_SEARCH_RADIUS, 0},                                     // east
        {-(ALIGN_HUB_SEARCH_RADIUS/2), -(ALIGN_HUB_SEARCH_RADIUS/2)},     // NW
        {-(ALIGN_HUB_SEARCH_RADIUS/2), (ALIGN_HUB_SEARCH_RADIUS/2)},      // SW
        {(ALIGN_HUB_SEARCH_RADIUS/2), (ALIGN_HUB_SEARCH_RADIUS/2)},       // SE
        {(ALIGN_HUB_SEARCH_RADIUS/2), -(ALIGN_HUB_SEARCH_RADIUS/2)},      // NE
    };

    int idx = bb->align_hub_scan_idx;
    if (idx < 0) idx = agent_id % 4;  // seed to different cardinal spoke

    int16_t tgt_mx = bb->home_hub_mx + offsets[idx][0];
    int16_t tgt_my = bb->home_hub_my + offsets[idx][1];

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    if (manhattan(pmx, pmy, tgt_mx, tgt_my) <= 2) {
        idx = (idx + 1) % 8;
        bb->align_hub_scan_idx = idx;
        tgt_mx = bb->home_hub_mx + offsets[idx][0];
        tgt_my = bb->home_hub_my + offsets[idx][1];
    }
    bb->align_hub_scan_idx = idx;

    return planky_get_action(s, tgt_mx, tgt_my, true);
}

__device__ bool planky_align_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    if (sf->inv_aligner_gear <= 0) return true;
    if (sf->inv_heart < 1) return true;
    return false;
}

__device__ int planky_align_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;
    bb->align_nav_steps++;

    planky_find_home_hub(s);

    // Priority 1: adjacent alignable junction
    int16_t tgt_mx = -1, tgt_my = -1;
    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    const int adj_dx[4] = {0, 0, -1, 1};
    const int adj_dy[4] = {-1, 1, 0, 0};
    for (int d = 0; d < 4; d++) {
        int16_t nx = pmx + adj_dx[d];
        int16_t ny = pmy + adj_dy[d];
        if (planky_is_alignable_target(s, nx, ny)) {
            tgt_mx = nx;
            tgt_my = ny;
            break;
        }
    }

    // Priority 2: existing cached target if still valid
    if (tgt_mx < 0 && bb->align_target_mx >= 0) {
        if (planky_is_alignable_target(s, bb->align_target_mx, bb->align_target_my)) {
            tgt_mx = bb->align_target_mx;
            tgt_my = bb->align_target_my;
        }
    }

    // Priority 3: find best (nearest) alignable junction with connectivity filter
    if (tgt_mx < 0) {
        int best_dist = 9999;
        for (int i = 0; i < s->num_specials; i++) {
            const PlankySpecialCell* sc = &s->specials[i];
            if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_junction) continue;
            if (sc->alignment != 0) continue;
            if (s->step_in_episode - sc->align_failed_step < ALIGN_COOLDOWN_STEPS) continue;
            if (!planky_is_connected_to_cogs_network(s, sc->mx, sc->my)) continue;
            int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), s->pos_x, s->pos_y);
            if (dist < best_dist) {
                best_dist = dist;
                tgt_mx = sc->mx;
                tgt_my = sc->my;
            }
        }
    }

    // No target: hub search pattern (not plain explore)
    if (tgt_mx < 0) {
        bb->align_nav_steps = 0;
        return planky_align_search_action(s, agent_id);
    }

    // Target changed?
    if (bb->align_target_mx != tgt_mx || bb->align_target_my != tgt_my) {
        bb->align_nav_steps = 0;
    }
    bb->align_target_mx = tgt_mx;
    bb->align_target_my = tgt_my;

    if (bb->align_nav_steps > ALIGN_MAX_NAV_STEPS) {
        PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
        if (sc) sc->align_failed_step = s->step_in_episode;
        bb->align_nav_steps = 0;
        return planky_align_search_action(s, agent_id);
    }

    int dist = manhattan(pmx, pmy, tgt_mx, tgt_my);

    if (dist <= 1) {
        PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
        if (sc) {
            sc->align_attempts++;
            if (sc->align_attempts > ALIGN_MAX_ATTEMPTS) {
                sc->align_failed_step = s->step_in_episode;
                sc->align_attempts = 0;
                return planky_align_search_action(s, agent_id);
            }
        }
        return planky_move_toward(pmx, pmy, tgt_mx, tgt_my);
    }

    // Reset attempts when moving toward target
    PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
    if (sc) sc->align_attempts = 0;
    return planky_get_action(s, tgt_mx, tgt_my, true);
}

// ---------------------------------------------------------------------------
// ScrambleJunction (scrambler: scramble enemy junctions)
// ---------------------------------------------------------------------------

__device__ bool planky_scramble_satisfied(
    PlankyAgentState* s, const PlankySelfFeatures* sf
) {
    if (sf->inv_scrambler_gear <= 0) return true;
    if (sf->inv_heart < 1) return true;
    return false;
}

__device__ int planky_scramble_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;
    bb->scramble_nav_steps++;

    // Find best enemy (clips) junction
    // Score by number of nearby neutral junctions it blocks
    int16_t tgt_mx = -1, tgt_my = -1;
    int best_blocked = -1;
    int best_dist = 9999;

    // First pass: collect enemy junctions
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_junction) continue;
        if (sc->alignment != 2) continue;  // want clips
        if (s->step_in_episode - sc->scramble_failed_step < SCRAMBLE_COOLDOWN_STEPS) continue;

        // Count nearby neutral junctions
        int blocked = 0;
        for (int j = 0; j < s->num_specials; j++) {
            if (j == i) continue;
            const PlankySpecialCell* nsc = &s->specials[j];
            if (s->map[nsc->my * s->map_w + nsc->mx].tag != d_planky_cfg.tag_junction) continue;
            if (nsc->alignment != 0) continue;
            if (manhattan(sc->mx, sc->my, nsc->mx, nsc->my) <= JUNCTION_AOE_RANGE) {
                blocked++;
            }
        }

        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), s->pos_x, s->pos_y);
        if (blocked > best_blocked || (blocked == best_blocked && dist < best_dist)) {
            best_blocked = blocked;
            best_dist = dist;
            tgt_mx = sc->mx;
            tgt_my = sc->my;
        }
    }

    if (tgt_mx < 0) {
        bb->scramble_nav_steps = 0;
        return planky_explore(s, agent_id);
    }

    if (bb->scramble_target_mx != tgt_mx || bb->scramble_target_my != tgt_my) {
        bb->scramble_nav_steps = 0;
    }
    bb->scramble_target_mx = tgt_mx;
    bb->scramble_target_my = tgt_my;

    if (bb->scramble_nav_steps > SCRAMBLE_MAX_NAV_STEPS) {
        PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
        if (sc) sc->scramble_failed_step = s->step_in_episode;
        bb->scramble_nav_steps = 0;
        return planky_explore(s, agent_id);
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    int dist = manhattan(pmx, pmy, tgt_mx, tgt_my);

    if (dist <= 1) {
        PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
        if (sc) {
            sc->scramble_attempts++;
            if (sc->scramble_attempts > SCRAMBLE_MAX_ATTEMPTS) {
                sc->scramble_failed_step = s->step_in_episode;
                sc->scramble_attempts = 0;
                return planky_explore(s, agent_id);
            }
        }
        return planky_move_toward(pmx, pmy, tgt_mx, tgt_my);
    }

    PlankySpecialCell* sc = planky_find_special(s, tgt_mx, tgt_my);
    if (sc) sc->scramble_attempts = 0;
    return planky_get_action(s, tgt_mx, tgt_my, true);
}

// ---------------------------------------------------------------------------
// FallbackMine (aligner/scrambler: mine when team insufficient)
// ---------------------------------------------------------------------------

__device__ int planky_fallback_mine_execute(
    PlankyAgentState* s, const PlankySelfFeatures* sf, int agent_id
) {
    PlankyBlackboard* bb = &s->bb;
    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    // Find any usable extractor
    int16_t ext_mx, ext_my;
    bool found = false;
    int best_dist = 9999;
    for (int r = 0; r < NUM_RESOURCES; r++) {
        int16_t emx, emy;
        if (planky_find_extractor(s, r, s->step_in_episode, &emx, &emy)) {
            int dist = manhattan(pmx, pmy, emx, emy);
            if (dist < best_dist) {
                best_dist = dist;
                ext_mx = emx;
                ext_my = emy;
                found = true;
            }
        }
    }

    if (found && best_dist <= 1) {
        int cargo = planky_cargo_total(sf);
        bool cargo_increased = (bb->fb_last_cargo >= 0) && (cargo > bb->fb_last_cargo);
        bb->fb_last_cargo = (int16_t)cargo;
        if (cargo_increased && cargo < planky_cargo_capacity(sf)) {
            return planky_move_toward(pmx, pmy, ext_mx, ext_my);
        }
    }

    // Deposit cargo (no failure filter — matches Nim's findDeposit)
    if (planky_cargo_total(sf) > 0) {
        int16_t dep_mx, dep_my;
        if (planky_find_depot(s, s->step_in_episode, false, &dep_mx, &dep_my)) {
            int dist = manhattan(pmx, pmy, dep_mx, dep_my);
            if (dist <= 1) {
                return planky_move_toward(pmx, pmy, dep_mx, dep_my);
            }
            return planky_get_action(s, dep_mx, dep_my, true);
        }
    }

    if (found) {
        if (best_dist <= 1) {
            return planky_move_toward(pmx, pmy, ext_mx, ext_my);
        }
        return planky_get_action(s, ext_mx, ext_my, true);
    }

    return planky_explore(s, agent_id);
}

// ---------------------------------------------------------------------------
// SelectRole (stem: one-shot role assignment)
// ---------------------------------------------------------------------------

__device__ int planky_select_role_execute(PlankyAgentState* s, int agent_id) {
    PlankyBlackboard* bb = &s->bb;
    int role = (agent_id < 5) ? ROLE_MINER : ROLE_ALIGNER;
    bb->change_role = (int8_t)role;
    bb->role_selected = 1;
    return d_planky_cfg.act_noop;
}

// ---------------------------------------------------------------------------
// Main goal evaluation per role
// Returns action, or GOAL_SKIP if all goals satisfied
// ---------------------------------------------------------------------------

__device__ int planky_evaluate_goals(
    PlankyAgentState* s,
    const PlankySelfFeatures* sf,
    int agent_id
) {
    int role = s->effective_role;
    int action;

    switch (role) {
    case ROLE_MINER: {
        // Survive
        if (!planky_survive_satisfied(s, sf, 15)) {
            return planky_survive_execute(s, agent_id);
        }
        // EmergencyMine
        if (!planky_emergency_mine_satisfied(s, sf)) {
            return planky_emergency_mine_execute(s, sf, agent_id);
        }
        // GetMinerGear
        if (!planky_gear_satisfied(s, sf, ROLE_MINER)) {
            action = planky_gear_execute(s, sf, ROLE_MINER, agent_id);
            if (action != GOAL_SKIP) return action;
        }
        // ExploreHub
        if (!planky_explore_hub_satisfied(s, sf)) {
            return planky_explore_hub_execute(s, agent_id);
        }
        // PickResource
        if (!planky_pick_resource_satisfied(s, sf)) {
            action = planky_pick_resource_execute(s, sf);
            if (action != GOAL_SKIP) return action;
        }
        // DepositCargo
        if (!planky_deposit_satisfied(s, sf)) {
            action = planky_deposit_execute(s, sf, agent_id);
            if (action != GOAL_SKIP) return action;
        }
        // MineResource
        if (!planky_mine_satisfied(s, sf)) {
            return planky_mine_execute(s, sf, agent_id);
        }
        break;
    }

    case ROLE_SCOUT: {
        if (!planky_survive_satisfied(s, sf, 50)) {
            return planky_survive_execute(s, agent_id);
        }
        if (!planky_emergency_mine_satisfied(s, sf)) {
            return planky_emergency_mine_execute(s, sf, agent_id);
        }
        if (!planky_gear_satisfied(s, sf, ROLE_SCOUT)) {
            action = planky_gear_execute(s, sf, ROLE_SCOUT, agent_id);
            if (action != GOAL_SKIP) return action;
        }
        // Explore (never satisfied)
        return planky_explore(s, agent_id);
    }

    case ROLE_ALIGNER: {
        if (!planky_survive_satisfied(s, sf, 50)) {
            return planky_survive_execute(s, agent_id);
        }
        if (!planky_emergency_mine_satisfied(s, sf)) {
            return planky_emergency_mine_execute(s, sf, agent_id);
        }
        if (!planky_gear_satisfied(s, sf, ROLE_ALIGNER)) {
            action = planky_gear_execute(s, sf, ROLE_ALIGNER, agent_id);
            if (action != GOAL_SKIP) return action;
        }
        if (!planky_get_hearts_satisfied(s, sf)) {
            return planky_get_hearts_execute(s, sf, agent_id);
        }
        if (!planky_align_satisfied(s, sf)) {
            return planky_align_execute(s, sf, agent_id);
        }
        // FallbackMine (never satisfied when team insufficient)
        if (!planky_team_sufficient(sf) || planky_cargo_total(sf) > 0) {
            return planky_fallback_mine_execute(s, sf, agent_id);
        }
        break;
    }

    case ROLE_SCRAMBLER: {
        if (!planky_survive_satisfied(s, sf, 30)) {
            return planky_survive_execute(s, agent_id);
        }
        if (!planky_emergency_mine_satisfied(s, sf)) {
            return planky_emergency_mine_execute(s, sf, agent_id);
        }
        if (!planky_gear_satisfied(s, sf, ROLE_SCRAMBLER)) {
            action = planky_gear_execute(s, sf, ROLE_SCRAMBLER, agent_id);
            if (action != GOAL_SKIP) return action;
        }
        if (!planky_get_hearts_satisfied(s, sf)) {
            return planky_get_hearts_execute(s, sf, agent_id);
        }
        if (!planky_scramble_satisfied(s, sf)) {
            return planky_scramble_execute(s, sf, agent_id);
        }
        if (!planky_team_sufficient(sf) || planky_cargo_total(sf) > 0) {
            return planky_fallback_mine_execute(s, sf, agent_id);
        }
        break;
    }

    case ROLE_STEM: {
        if (!planky_survive_satisfied(s, sf, 20)) {
            return planky_survive_execute(s, agent_id);
        }
        if (!planky_emergency_mine_satisfied(s, sf)) {
            return planky_emergency_mine_execute(s, sf, agent_id);
        }
        if (!s->bb.role_selected) {
            return planky_select_role_execute(s, agent_id);
        }
        break;
    }
    }

    // All goals satisfied — idle
    return d_planky_cfg.act_noop;
}
