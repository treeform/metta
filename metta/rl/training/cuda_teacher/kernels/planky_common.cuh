#pragma once

#include "shared.cuh"
#include "priority_queue.cuh"

// ---------------------------------------------------------------------------
// Planky constants
// ---------------------------------------------------------------------------
#define PLANKY_MAX_SPECIAL_CELLS 64
#define PLANKY_POS_HISTORY_LEN 30
#define PLANKY_MAX_PATH 64

// Role IDs
#define ROLE_MINER     0
#define ROLE_SCOUT     1
#define ROLE_ALIGNER   2
#define ROLE_SCRAMBLER  3
#define ROLE_STEM      4

// Resource indices
#define RES_CARBON    0
#define RES_OXYGEN    1
#define RES_GERMANIUM 2
#define RES_SILICON   3
#define NUM_RESOURCES 4

// Goal constants
#define JUNCTION_AOE_RANGE       10
#define HP_SAFETY_MARGIN         10
#define TEAM_SUFFICIENT    100

#define GEAR_MAX_BUMPS           5
#define GEAR_MAX_TOTAL_ATTEMPTS  80
#define GEAR_RETRY_INTERVAL      150

#define HEART_MAX_HUB_BUMPS      5
#define HEART_COOLDOWN_STEPS     30
#define HEART_RESERVE            1

#define MINE_MAX_ATTEMPTS        5
#define MINE_FAIL_COOLDOWN       30
#define DEPOSIT_MAX_ATTEMPTS     5
#define DEPOSIT_FAIL_COOLDOWN    100

#define ALIGN_MAX_ATTEMPTS       5
#define ALIGN_MAX_NAV_STEPS      40
#define ALIGN_COOLDOWN_STEPS     50
#define ALIGN_CONNECTIVITY_RADIUS_SQ  225  // 15*15, squared Euclidean
#define ALIGN_HUB_SEARCH_RADIUS       15

#define SCRAMBLE_MAX_ATTEMPTS    5
#define SCRAMBLE_MAX_NAV_STEPS   40
#define SCRAMBLE_COOLDOWN_STEPS  50

#define EMERGENCY_CRITICAL_LOW   3
#define EMERGENCY_RECOVERY       8

#define PICK_REEVALUATE_INTERVAL 50
#define PICK_CRITICAL_THRESHOLD  20

// Cargo capacity
#define CARGO_NORMAL   4
#define CARGO_MINER    40

// ---------------------------------------------------------------------------
// PlankyEnvConfig — lives in __constant__ memory
// ---------------------------------------------------------------------------

struct PlankyEnvConfig {
    // Action IDs
    int16_t act_noop;
    int16_t act_move_north, act_move_south, act_move_west, act_move_east;
    int16_t act_vibe_miner, act_vibe_scout, act_vibe_aligner, act_vibe_scrambler;

    // Feature IDs — self inventory
    int16_t feat_tag, feat_group, feat_vibe, feat_last_action;
    int16_t feat_inv_energy, feat_inv_hp;
    int16_t feat_inv_carbon, feat_inv_oxygen, feat_inv_germanium, feat_inv_silicon;
    int16_t feat_inv_heart, feat_inv_influence;
    // Gear (boolean: >0 means equipped)
    int16_t feat_inv_miner, feat_inv_scout, feat_inv_aligner, feat_inv_scrambler;
    // Power features
    int16_t feat_inv_carbon_p1, feat_inv_carbon_p2;
    int16_t feat_inv_oxygen_p1, feat_inv_oxygen_p2;
    int16_t feat_inv_germanium_p1, feat_inv_germanium_p2;
    int16_t feat_inv_silicon_p1, feat_inv_silicon_p2;
    int16_t feat_inv_heart_p1, feat_inv_heart_p2;
    int16_t feat_inv_hp_p1, feat_inv_hp_p2;
    // Team inventory (hub-based, from team:* features)
    int16_t feat_team_carbon, feat_team_oxygen;
    int16_t feat_team_germanium, feat_team_silicon;
    int16_t feat_team_heart, feat_team_influence;
    int16_t feat_team_carbon_p1, feat_team_carbon_p2;
    int16_t feat_team_oxygen_p1, feat_team_oxygen_p2;
    int16_t feat_team_germanium_p1, feat_team_germanium_p2;
    int16_t feat_team_silicon_p1, feat_team_silicon_p2;
    int16_t feat_team_heart_p1, feat_team_heart_p2;
    int16_t feat_team_influence_p1, feat_team_influence_p2;
    // Entity features
    int16_t feat_remaining_uses;
    int16_t feat_territory_here, feat_territory_north, feat_territory_south;
    int16_t feat_territory_west, feat_territory_east;
    int16_t feat_clipped;
    // Position features
    int16_t feat_lp_east, feat_lp_west, feat_lp_north, feat_lp_south;

    // Tag IDs
    int16_t tag_agent, tag_wall, tag_hub, tag_chest, tag_junction;
    int16_t tag_carbon_ext, tag_oxygen_ext, tag_germanium_ext, tag_silicon_ext;
    int16_t tag_miner, tag_scout, tag_aligner, tag_scrambler;
    // Alignment tags (multi-tag entities: hub may have both type:hub + team:cogs)
    int16_t tag_team_cogs, tag_team_clips;

    // Vibe IDs (index into vibe names derived from change_vibe_* actions)
    int16_t vibe_miner, vibe_scout, vibe_aligner, vibe_scrambler;
    int16_t vibe_default, vibe_gear;

    // Observation dimensions
    int16_t obs_half_w, obs_half_h;
    int16_t num_tokens, token_dim;

    // Inventory reconstruction base
    int16_t inventory_token_base;
};

__constant__ PlankyEnvConfig d_planky_cfg;

// Large enough for current batched Cogsguard rollouts.
constexpr int kMaxPlankyAgentRoles = 4096;
__constant__ int8_t d_agent_roles[kMaxPlankyAgentRoles];

// Agent ID of first aligner that converts to scrambler at step 1000
// -1 if none
__constant__ int d_convert_scrambler_id;

// ---------------------------------------------------------------------------
// PlankySpecialCell — entity data stored on the map
// ---------------------------------------------------------------------------

struct PlankySpecialCell {
    int16_t mx, my;
    int8_t tag;               // original tag (for finding by kind)
    int8_t alignment;         // 0=none, 1=cogs, 2=clips
    uint8_t team_tag_alignment; // 1 if alignment was set by explicit team:* tag
    int8_t remaining_uses;    // -1 if absent; 0 = depleted
    int16_t inventory_amount; // total inv across all resources, -1 if unknown
    // Failure tracking (per-location)
    int16_t mine_failed_step;
    int16_t deposit_failed_step;
    int16_t align_failed_step;
    int16_t scramble_failed_step;
    int8_t mine_attempts;
    int8_t deposit_attempts;
    int8_t align_attempts;
    int8_t scramble_attempts;
};

// ---------------------------------------------------------------------------
// PlankyBlackboard — flattened blackboard state per agent
// ---------------------------------------------------------------------------

struct PlankyBlackboard {
    // Resource targeting
    int8_t target_resource;         // RES_* or -1
    int16_t target_resource_step;
    int8_t bottleneck_target;       // RES_* or -1

    // Deposit state
    uint8_t depositing;             // bool
    int16_t deposit_last_cargo;
    uint8_t at_extractor;           // bool

    // Emergency mine
    uint8_t emergency_mine_active;  // bool
    int16_t emg_last_cargo;
    int16_t fb_last_cargo;

    // Gear tracking (one set, for current role's gear goal)
    int16_t gear_total_attempts;
    int16_t gear_giveup_step;
    int16_t gear_bump_count;
    int16_t gear_last_dist;

    // Hearts
    int16_t heart_hub_bumps;
    int16_t heart_cooldown_until;

    // Hub exploration
    int8_t hub_corner_idx;

    // Move tracking
    uint8_t last_was_move;          // bool
    int16_t move_fail_count;
    int16_t last_pos_x, last_pos_y;
    uint8_t has_last_pos;           // bool

    // Align/scramble navigation step counters
    int16_t align_nav_steps;
    int16_t align_target_mx, align_target_my;
    int16_t scramble_nav_steps;
    int16_t scramble_target_mx, scramble_target_my;

    // Alignment home hub (cached once, never cleared)
    int16_t home_hub_mx, home_hub_my;
    uint8_t has_home_hub;
    int8_t align_hub_scan_idx;  // search pattern index, -1 = unset

    // Role switching
    int8_t change_role;             // ROLE_* or -1 (no change)
    uint8_t role_selected;          // stem one-shot done

    // Cargo tracking for mine/deposit progress
    int16_t prev_cargo;
    int16_t prev_deposit_cargo;
};

// ---------------------------------------------------------------------------
// Self-features parsed from observations
// ---------------------------------------------------------------------------

struct PlankySelfFeatures {
    int inv_energy, inv_hp, inv_hp_p1, inv_hp_p2;
    int inv_carbon, inv_carbon_p1, inv_carbon_p2;
    int inv_oxygen, inv_oxygen_p1, inv_oxygen_p2;
    int inv_germanium, inv_germanium_p1, inv_germanium_p2;
    int inv_silicon, inv_silicon_p1, inv_silicon_p2;
    int inv_heart, inv_heart_p1, inv_heart_p2;
    int inv_influence;
    int inv_miner, inv_scout, inv_aligner_gear, inv_scrambler_gear;
    int current_vibe;
    int last_action;
    int lp_east, lp_west, lp_north, lp_south;
    // Team inventory (hub-based)
    int team_carbon, team_carbon_p1, team_carbon_p2;
    int team_oxygen, team_oxygen_p1, team_oxygen_p2;
    int team_germanium, team_germanium_p1, team_germanium_p2;
    int team_silicon, team_silicon_p1, team_silicon_p2;
    int team_heart, team_heart_p1, team_heart_p2;
    int team_influence, team_influence_p1, team_influence_p2;
};

// ---------------------------------------------------------------------------
// PlankyAgentState — per-agent persistent state
// ---------------------------------------------------------------------------

struct PlankyAgentState {
    // Position (world coordinates, relative to spawn)
    int16_t pos_x, pos_y;

    // Runtime map dimensions (set once at init, same for all agents in a batch)
    int map_w, map_h;

    // Compact map — external buffer, map[my * map_w + mx]
    CellCompact* map;

    // Seen bitfield — external buffer, map_w * map_h bits
    uint32_t* seen;

    // Special cells (entities: hubs, junctions, extractors, gear stations)
    PlankySpecialCell specials[PLANKY_MAX_SPECIAL_CELLS];
    int8_t num_specials;

    // Blackboard (persistent per-agent state)
    PlankyBlackboard bb;

    // Role
    int8_t assigned_role;     // from d_agent_roles
    int8_t effective_role;    // current active role
    int16_t step_in_episode;

    // Navigator state
    int16_t pos_history[PLANKY_POS_HISTORY_LEN][2]; // (x, y) ring buffer
    int8_t pos_history_len;
    int8_t pos_history_start;

    // Cached path
    int16_t cached_path[PLANKY_MAX_PATH][2];
    int8_t cached_path_len;
    int16_t cached_target_mx, cached_target_my;
    uint8_t cached_reach_adjacent;
    uint8_t has_cached_target;
    int16_t expected_pos_mx, expected_pos_my;  // where agent should be if it followed last suggestion

    // First step flag
    uint8_t first_step;

    // RNG (Nim-compatible xoroshiro128+)
    NimRng rng;

    // Convert to scrambler step (-1 if not applicable)
    int16_t convert_scrambler_step;

    // A* working storage — external tensors, pointers set per kernel call
    // astar_g[map_h * map_w]: g-score per cell (0x7FFF = unvisited)
    // astar_from[map_h * map_w * 2]: parent coords (0=mx, 1=my; -1 = start sentinel)
    int16_t* astar_g;
    int16_t* astar_from;
};

// ---------------------------------------------------------------------------
// Planky utility functions
// ---------------------------------------------------------------------------

// Direction delta -> move action (uses d_planky_cfg)
__device__ __forceinline__ int planky_delta_to_action(int dx, int dy) {
    if (dx == 1)  return d_planky_cfg.act_move_east;
    if (dx == -1) return d_planky_cfg.act_move_west;
    if (dy == -1) return d_planky_cfg.act_move_north;
    if (dy == 1)  return d_planky_cfg.act_move_south;
    return d_planky_cfg.act_noop;
}

// Walkability for planky (same logic, different config)
__device__ __forceinline__ bool planky_is_walkable(const PlankyAgentState* s, int mx, int my) {
    if (!in_map(mx, my, s->map_w, s->map_h)) return false;
    const CellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return true;  // unknown cells are walkable
    if (c->tag == d_planky_cfg.tag_wall) return false;
    if (c->flags & 2) return false;    // group_present -> agent there
    return true;
}

// Has agent at position
__device__ __forceinline__ bool planky_has_agent(const PlankyAgentState* s, int mx, int my) {
    if (!in_map(mx, my, s->map_w, s->map_h)) return false;
    return s->map[my * s->map_w + mx].flags & 2;
}

// Is a structure (non-wall, non-agent entity that blocks movement)
__device__ __forceinline__ bool planky_is_structure(const PlankyAgentState* s, int mx, int my) {
    if (!in_map(mx, my, s->map_w, s->map_h)) return false;
    const CellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return false;
    int8_t t = c->tag;
    if (t == -1) return false;
    if (t == d_planky_cfg.tag_wall) return false;
    if (t == d_planky_cfg.tag_agent) return false;
    // Anything else with a tag is a structure
    return t == d_planky_cfg.tag_hub || t == d_planky_cfg.tag_chest ||
           t == d_planky_cfg.tag_junction ||
           t == d_planky_cfg.tag_carbon_ext || t == d_planky_cfg.tag_oxygen_ext ||
           t == d_planky_cfg.tag_germanium_ext || t == d_planky_cfg.tag_silicon_ext ||
           t == d_planky_cfg.tag_miner || t == d_planky_cfg.tag_scout ||
           t == d_planky_cfg.tag_aligner || t == d_planky_cfg.tag_scrambler;
}

// Traversable for A* (not wall, not structure, not agent)
__device__ __forceinline__ bool planky_is_traversable(const PlankyAgentState* s, int mx, int my, bool allow_unknown) {
    if (!in_map(mx, my, s->map_w, s->map_h)) return false;
    const CellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return allow_unknown;  // unexplored
    if (c->tag == d_planky_cfg.tag_wall) return false;
    if (c->flags & 2) return false;  // agent present
    if (planky_is_structure(s, mx, my)) return false;
    return true;
}

// Seen bitfield wrappers
__device__ __forceinline__ bool planky_is_seen(const PlankyAgentState* s, int mx, int my) {
    return is_seen_bit(s->seen, mx, my, s->map_w);
}

__device__ __forceinline__ void planky_set_seen(PlankyAgentState* s, int mx, int my) {
    set_seen_bit(s->seen, mx, my, s->map_w);
}

// Special cell operations
__device__ PlankySpecialCell* planky_find_special(PlankyAgentState* s, int mx, int my) {
    for (int i = 0; i < s->num_specials; i++) {
        if (s->specials[i].mx == mx && s->specials[i].my == my)
            return &s->specials[i];
    }
    return nullptr;
}

__device__ const PlankySpecialCell* planky_find_special(const PlankyAgentState* s, int mx, int my) {
    for (int i = 0; i < s->num_specials; i++) {
        if (s->specials[i].mx == mx && s->specials[i].my == my)
            return &s->specials[i];
    }
    return nullptr;
}

__device__ PlankySpecialCell* planky_upsert_special(PlankyAgentState* s, int mx, int my) {
    PlankySpecialCell* existing = planky_find_special(s, mx, my);
    if (existing) return existing;
    if (s->num_specials >= PLANKY_MAX_SPECIAL_CELLS) return nullptr;
    PlankySpecialCell* sc = &s->specials[s->num_specials++];
    *sc = {};
    sc->mx = mx;
    sc->my = my;
    sc->tag = -1;
    sc->alignment = 0;
    sc->remaining_uses = -1;
    sc->inventory_amount = -1;
    sc->mine_failed_step = -9999;
    sc->deposit_failed_step = -9999;
    sc->align_failed_step = -9999;
    sc->scramble_failed_step = -9999;
    return sc;
}

// Reconstruct inventory using planky's config
__device__ __forceinline__ int planky_reconstruct_inv(int base, int p1, int p2) {
    return reconstruct_inventory_val(base, p1, p2, d_planky_cfg.inventory_token_base);
}

// Tag helpers
__device__ __forceinline__ bool planky_is_special_tag(int8_t tag) {
    return tag == d_planky_cfg.tag_hub ||
           tag == d_planky_cfg.tag_chest ||
           tag == d_planky_cfg.tag_junction ||
           tag == d_planky_cfg.tag_carbon_ext ||
           tag == d_planky_cfg.tag_oxygen_ext ||
           tag == d_planky_cfg.tag_germanium_ext ||
           tag == d_planky_cfg.tag_silicon_ext ||
           tag == d_planky_cfg.tag_miner ||
           tag == d_planky_cfg.tag_scout ||
           tag == d_planky_cfg.tag_aligner ||
           tag == d_planky_cfg.tag_scrambler;
}

// Is this tag an extractor?
__device__ __forceinline__ bool planky_is_extractor_tag(int8_t tag) {
    return tag == d_planky_cfg.tag_carbon_ext ||
           tag == d_planky_cfg.tag_oxygen_ext ||
           tag == d_planky_cfg.tag_germanium_ext ||
           tag == d_planky_cfg.tag_silicon_ext;
}

// Map resource index to extractor tag
__device__ __forceinline__ int16_t planky_resource_extractor_tag(int res_idx) {
    switch (res_idx) {
        case RES_CARBON:    return d_planky_cfg.tag_carbon_ext;
        case RES_OXYGEN:    return d_planky_cfg.tag_oxygen_ext;
        case RES_GERMANIUM: return d_planky_cfg.tag_germanium_ext;
        case RES_SILICON:   return d_planky_cfg.tag_silicon_ext;
        default: return -2;
    }
}

// Gear station tag for a role
__device__ __forceinline__ int16_t planky_gear_station_tag(int role) {
    switch (role) {
        case ROLE_MINER:     return d_planky_cfg.tag_miner;
        case ROLE_SCOUT:     return d_planky_cfg.tag_scout;
        case ROLE_ALIGNER:   return d_planky_cfg.tag_aligner;
        case ROLE_SCRAMBLER:  return d_planky_cfg.tag_scrambler;
        default: return -2;
    }
}

// Vibe action for a role
__device__ __forceinline__ int planky_vibe_action_for_role(int role) {
    switch (role) {
        case ROLE_MINER:     return d_planky_cfg.act_vibe_miner;
        case ROLE_SCOUT:     return d_planky_cfg.act_vibe_scout;
        case ROLE_ALIGNER:   return d_planky_cfg.act_vibe_aligner;
        case ROLE_SCRAMBLER:  return d_planky_cfg.act_vibe_scrambler;
        default: return d_planky_cfg.act_noop;
    }
}

// Map vibe ID to role
__device__ __forceinline__ int planky_vibe_to_role(int vibe_id) {
    if (vibe_id == d_planky_cfg.vibe_miner)     return ROLE_MINER;
    if (vibe_id == d_planky_cfg.vibe_scout)      return ROLE_SCOUT;
    if (vibe_id == d_planky_cfg.vibe_aligner)    return ROLE_ALIGNER;
    if (vibe_id == d_planky_cfg.vibe_scrambler)   return ROLE_SCRAMBLER;
    return -1;  // unknown/default/gear
}

// Cargo total and capacity
__device__ __forceinline__ int planky_cargo_total(const PlankySelfFeatures* sf) {
    int c = (sf->inv_carbon < 0) ? 0 : sf->inv_carbon;
    int o = (sf->inv_oxygen < 0) ? 0 : sf->inv_oxygen;
    int g = (sf->inv_germanium < 0) ? 0 : sf->inv_germanium;
    int s = (sf->inv_silicon < 0) ? 0 : sf->inv_silicon;
    return c + o + g + s;
}

__device__ __forceinline__ int planky_cargo_capacity(const PlankySelfFeatures* sf) {
    return (sf->inv_miner > 0) ? CARGO_MINER : CARGO_NORMAL;
}

// Has gear for role
__device__ __forceinline__ bool planky_has_gear(const PlankySelfFeatures* sf, int role) {
    switch (role) {
        case ROLE_MINER:     return sf->inv_miner > 0;
        case ROLE_SCOUT:      return sf->inv_scout > 0;
        case ROLE_ALIGNER:   return sf->inv_aligner_gear > 0;
        case ROLE_SCRAMBLER:  return sf->inv_scrambler_gear > 0;
        default: return false;
    }
}

// Team resource amount by index
__device__ __forceinline__ int planky_team_resource(const PlankySelfFeatures* sf, int res_idx) {
    switch (res_idx) {
        case RES_CARBON:    return sf->team_carbon;
        case RES_OXYGEN:    return sf->team_oxygen;
        case RES_GERMANIUM: return sf->team_germanium;
        case RES_SILICON:   return sf->team_silicon;
        default: return 0;
    }
}

// Check if team resources are all above threshold
__device__ __forceinline__ bool planky_team_sufficient(const PlankySelfFeatures* sf) {
    return sf->team_carbon > TEAM_SUFFICIENT &&
           sf->team_oxygen > TEAM_SUFFICIENT &&
           sf->team_germanium > TEAM_SUFFICIENT &&
           sf->team_silicon > TEAM_SUFFICIENT;
}

// Navigator position history management
__device__ void planky_nav_add_pos(PlankyAgentState* s, int16_t mx, int16_t my) {
    if (s->pos_history_len < PLANKY_POS_HISTORY_LEN) {
        int idx = s->pos_history_len;
        s->pos_history[idx][0] = mx;
        s->pos_history[idx][1] = my;
        s->pos_history_len++;
    } else {
        // Overwrite oldest (circular)
        int idx = s->pos_history_start;
        s->pos_history[idx][0] = mx;
        s->pos_history[idx][1] = my;
        s->pos_history_start = (s->pos_history_start + 1) % PLANKY_POS_HISTORY_LEN;
    }
}

__device__ void planky_nav_get_pos(const PlankyAgentState* s, int i, int16_t* mx, int16_t* my) {
    int actual_len = s->pos_history_len;
    int start = (actual_len < PLANKY_POS_HISTORY_LEN) ? 0 : s->pos_history_start;
    int idx = (start + i) % PLANKY_POS_HISTORY_LEN;
    *mx = s->pos_history[idx][0];
    *my = s->pos_history[idx][1];
}

__device__ int planky_nav_history_len(const PlankyAgentState* s) {
    return (s->pos_history_len < PLANKY_POS_HISTORY_LEN) ? s->pos_history_len : PLANKY_POS_HISTORY_LEN;
}

__device__ void planky_nav_clear_cache(PlankyAgentState* s) {
    s->cached_path_len = 0;
    s->has_cached_target = 0;
    s->cached_reach_adjacent = 0;
    s->expected_pos_mx = -1;
    s->expected_pos_my = -1;
}

// Map scan: find nearest cell with matching tag
__device__ bool planky_find_nearest_tag(
    const PlankyAgentState* s, int16_t tag_id,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = 9999;
    bool found = false;
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const CellCompact* cell = &s->map[my * s->map_w + mx];
            if (!(cell->flags & 1)) continue;
            if (cell->tag != tag_id) continue;
            int dist = manhattan(to_wx(mx, s->map_w), to_wy(my, s->map_h), wx, wy);
            if (dist < best_dist) {
                best_dist = dist;
                *out_mx = (int16_t)mx;
                *out_my = (int16_t)my;
                found = true;
            }
        }
    }
    return found;
}

// Find nearest special cell matching criteria
__device__ bool planky_find_nearest_special(
    const PlankyAgentState* s,
    int16_t tag_id,           // -2 to skip tag check; -1 for any
    int8_t alignment_filter,  // 0=any, 1=cogs, 2=clips, 3=none-only
    bool skip_depleted,       // skip remaining_uses == 0
    bool skip_zero_inv,       // skip inventory_amount == 0
    bool skip_recently_failed_mine,
    int16_t current_step,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = 9999;
    bool found = false;
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        if (tag_id != -1) {
            const CellCompact* cell = &s->map[sc->my * s->map_w + sc->mx];
            if (tag_id == -2) {
                // Accept any tag — skip filter
            } else if (cell->tag != tag_id) {
                continue;
            }
        }
        if (alignment_filter == 1 && sc->alignment != 1) continue;  // want cogs
        if (alignment_filter == 2 && sc->alignment != 2) continue;  // want clips
        if (alignment_filter == 3 && sc->alignment != 0) continue;  // want none
        if (skip_depleted && sc->remaining_uses == 0) continue;
        if (skip_zero_inv && sc->inventory_amount == 0) continue;
        if (skip_recently_failed_mine && (current_step - sc->mine_failed_step < MINE_FAIL_COOLDOWN)) continue;

        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), wx, wy);
        if (dist < best_dist) {
            best_dist = dist;
            *out_mx = sc->mx;
            *out_my = sc->my;
            found = true;
        }
    }
    return found;
}

// Find nearest hub or cogs junction (safe zone — any hub counts)
__device__ bool planky_find_nearest_safe_zone(
    const PlankyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = 9999;
    bool found = false;
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        const CellCompact* cell = &s->map[sc->my * s->map_w + sc->mx];
        bool is_hub = (cell->tag == d_planky_cfg.tag_hub);
        bool is_cogs_junction = (cell->tag == d_planky_cfg.tag_junction && sc->alignment == 1);
        if (!is_hub && !is_cogs_junction) continue;
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), wx, wy);
        if (dist < best_dist) {
            best_dist = dist;
            *out_mx = sc->mx;
            *out_my = sc->my;
            found = true;
        }
    }
    return found;
}

// Find nearest cogs-aligned hub
__device__ bool planky_find_nearest_cogs_hub(
    const PlankyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = 9999;
    bool found = false;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        if (s->map[sc->my * s->map_w + sc->mx].tag != d_planky_cfg.tag_hub) continue;
        if (sc->alignment != 1) continue;  // cogs only
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), s->pos_x, s->pos_y);
        if (dist < best_dist) {
            best_dist = dist;
            *out_mx = sc->mx;
            *out_my = sc->my;
            found = true;
        }
    }
    return found;
}

// Check if agent is in a safe zone (within AOE range of hub or cogs junction)
__device__ bool planky_in_safe_zone(const PlankyAgentState* s) {
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        const CellCompact* cell = &s->map[sc->my * s->map_w + sc->mx];
        bool is_hub = (cell->tag == d_planky_cfg.tag_hub);
        bool is_cogs_junction = (cell->tag == d_planky_cfg.tag_junction && sc->alignment == 1);
        if (!is_hub && !is_cogs_junction) continue;
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), wx, wy);
        if (dist <= JUNCTION_AOE_RANGE) return true;
    }
    return false;
}

// Find nearest cogs depot (cogs hub or cogs junction).
// skip_recently_failed: true for DepositCargo, false for Emergency/FallbackMine
// (Nim's findCogsDepot checks failure, findDeposit does not.)
__device__ bool planky_find_depot(
    const PlankyAgentState* s,
    int16_t current_step,
    bool skip_recently_failed,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = 9999;
    bool found = false;
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        const CellCompact* cell = &s->map[sc->my * s->map_w + sc->mx];
        bool is_cogs_hub = (cell->tag == d_planky_cfg.tag_hub && sc->alignment == 1);
        bool is_cogs_junction = (cell->tag == d_planky_cfg.tag_junction && sc->alignment == 1);
        if (!is_cogs_hub && !is_cogs_junction) continue;
        if (skip_recently_failed && current_step - sc->deposit_failed_step < DEPOSIT_FAIL_COOLDOWN) continue;
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), wx, wy);
        if (dist < best_dist) {
            best_dist = dist;
            *out_mx = sc->mx;
            *out_my = sc->my;
            found = true;
        }
    }
    return found;
}

// Find nearest extractor for a resource, skipping depleted/failed/empty
__device__ bool planky_find_extractor(
    const PlankyAgentState* s,
    int res_idx,
    int16_t current_step,
    int16_t* out_mx, int16_t* out_my
) {
    int16_t ext_tag = planky_resource_extractor_tag(res_idx);
    int best_dist = 9999;
    bool found = false;
    int wx = s->pos_x;
    int wy = s->pos_y;
    for (int i = 0; i < s->num_specials; i++) {
        const PlankySpecialCell* sc = &s->specials[i];
        const CellCompact* cell = &s->map[sc->my * s->map_w + sc->mx];
        if (cell->tag != ext_tag) continue;
        if (sc->remaining_uses == 0) continue;
        if (sc->inventory_amount == 0) continue;
        if (current_step - sc->mine_failed_step < MINE_FAIL_COOLDOWN) continue;
        int dist = manhattan(to_wx(sc->mx, s->map_w), to_wy(sc->my, s->map_h), wx, wy);
        if (dist < best_dist) {
            best_dist = dist;
            *out_mx = sc->mx;
            *out_my = sc->my;
            found = true;
        }
    }
    return found;
}

// moveToward: greedy bump (exactly adjacent → walk into target)
__device__ int planky_move_toward(int cur_mx, int cur_my, int tgt_mx, int tgt_my) {
    int dr = tgt_my - cur_my;
    int dc = tgt_mx - cur_mx;
    if (dr == 1 && dc == 0) return d_planky_cfg.act_move_south;
    if (dr == -1 && dc == 0) return d_planky_cfg.act_move_north;
    if (dr == 0 && dc == 1) return d_planky_cfg.act_move_east;
    if (dr == 0 && dc == -1) return d_planky_cfg.act_move_west;
    // Greedy: prefer larger axis
    int adr = (dr < 0) ? -dr : dr;
    int adc = (dc < 0) ? -dc : dc;
    if (adr >= adc) {
        if (dr > 0) return d_planky_cfg.act_move_south;
        if (dr < 0) return d_planky_cfg.act_move_north;
    }
    if (dc > 0) return d_planky_cfg.act_move_east;
    if (dc < 0) return d_planky_cfg.act_move_west;
    return d_planky_cfg.act_move_north;
}
