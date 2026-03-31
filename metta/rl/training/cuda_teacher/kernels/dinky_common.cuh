#pragma once

#include <cstdint>
#include <climits>

// ---------------------------------------------------------------------------
// Grid dimensions
// ---------------------------------------------------------------------------
#define DINKY_MAX_SPECIAL 32
#define DINKY_MAX_TROUBLED 16
#define DINKY_HEAP_MAX 1024
#define DINKY_ASTAR_MAX_EXPAND 3584
#define DINKY_BFS_MAX 1536

// ---------------------------------------------------------------------------
// Constants from dinky_agents.nim
// ---------------------------------------------------------------------------
#define DINKY_HEART_MAX 5
#define DINKY_CARGO_MAX 4
#define DINKY_MINER_CARGO_MAX 40
#define DINKY_SPAWN_SHIP_OFFSET 38
#define DINKY_LOW_RESOURCES 10
#define DINKY_JUNCTION_ALIGN_DIST_SQ 225  // 15*15
#define DINKY_RIG_CHANGE_COOLDOWN 40
#define DINKY_SETUP_TIME 30
#define DINKY_MAX_HP 90           // 100 - 10
#define DINKY_MAX_SCRAMBLER_HP 180 // 200 - 20

// ---------------------------------------------------------------------------
// Rig types (match dinky_agents.nim Rig enum)
// ---------------------------------------------------------------------------
#define DINKY_RIG_NONE 0
#define DINKY_RIG_ALIGNER 1
#define DINKY_RIG_SCRAMBLER 2
#define DINKY_RIG_MINER 3
#define DINKY_RIG_SCOUT 4

// Setup rig assignment order (dinky_agents.nim SetupRigOrder)
__device__ constexpr int8_t DINKY_SETUP_ORDER[] = {
    DINKY_RIG_ALIGNER, DINKY_RIG_SCRAMBLER,
    DINKY_RIG_ALIGNER, DINKY_RIG_SCRAMBLER,
    DINKY_RIG_ALIGNER, DINKY_RIG_MINER,
    DINKY_RIG_MINER, DINKY_RIG_MINER,
};
#define DINKY_SETUP_ORDER_LEN 8

// ---------------------------------------------------------------------------
// Cell data
// ---------------------------------------------------------------------------

struct DinkyCellCompact {
    int8_t tag;       // tag value, -1 = no tag
    uint8_t flags;    // bit 0: has_data
                      // bit 1: group_present (agent)
                      // bit 2: A* visited
                      // bit 3: BFS visited
                      // bit 4: written_this_step
                      // bits 5-6: A* came_from direction (0=E, 1=W, 2=N, 3=S)
    int8_t aoe_mask;  // -1=unknown, 0=neutral, 1=friendly, 2=hostile
    uint8_t jflags;   // bit 0: is_cogs, bit 1: is_clips, bit 2: is_clipped
};

// ---------------------------------------------------------------------------
// Special cells (hubs, extractors, stations)
// ---------------------------------------------------------------------------

struct DinkySpecialCell {
    int16_t mx, my;
    int8_t remaining_uses;
};

// ---------------------------------------------------------------------------
// Agent state
// ---------------------------------------------------------------------------

struct DinkyAgentState {
    // Position (world coords)
    int16_t pos_x, pos_y;

    // Map dimensions (runtime)
    int map_w, map_h;

    // Map (external pointer, allocated by Python: map_h * map_w cells)
    DinkyCellCompact* map;
    // Seen bitfield (external pointer: (map_h * map_w + 31) / 32 uint32s)
    uint32_t* seen;

    // Special cells
    DinkySpecialCell specials[DINKY_MAX_SPECIAL];
    int8_t num_specials;

    // Step counter
    int32_t step;

    // Rig state
    int8_t preferred_rig;
    int32_t last_rig_change_step;

    // Hub tracking
    uint8_t seen_hub;
    int16_t hub_mx, hub_my;

    // Key exploration locations (hub-relative)
    int16_t key_locs[8][2];
    int8_t num_key_locs;

    // Ship/spawn locations (enemy spawn targets for scramblers)
    int16_t ship_locs[4][2];
    int8_t ship_idx;

    // Troubled junctions (ring buffer)
    int16_t troubled[DINKY_MAX_TROUBLED][2];
    int8_t troubled_head, troubled_count;

    // Stuck detection
    int8_t last_actions[8];
    int8_t num_last_actions;

    // Healing
    uint8_t need_heal;

    // First step
    uint8_t first_step;

    // RNG (xorshift32)
    uint32_t rng_state;
};

// ---------------------------------------------------------------------------
// EnvConfig (constant memory)
// ---------------------------------------------------------------------------

struct DinkyEnvConfig {
    // Actions
    int16_t act_noop, act_move_north, act_move_south, act_move_west, act_move_east;

    // Feature IDs — self
    int16_t feat_tag, feat_group, feat_vibe, feat_last_action;
    int16_t feat_inv_energy, feat_inv_energy_p1;
    int16_t feat_inv_hp, feat_inv_hp_p1;
    int16_t feat_inv_carbon, feat_inv_carbon_p1;
    int16_t feat_inv_oxygen, feat_inv_oxygen_p1;
    int16_t feat_inv_germanium, feat_inv_germanium_p1;
    int16_t feat_inv_silicon, feat_inv_silicon_p1;
    int16_t feat_inv_heart, feat_inv_heart_p1;
    int16_t feat_inv_influence, feat_inv_influence_p1;
    int16_t feat_inv_aligner, feat_inv_aligner_p1;
    int16_t feat_inv_scrambler, feat_inv_scrambler_p1;
    int16_t feat_inv_miner, feat_inv_miner_p1;
    int16_t feat_inv_scout, feat_inv_scout_p1;

    // Team inventory
    int16_t feat_team_carbon, feat_team_carbon_p1;
    int16_t feat_team_oxygen, feat_team_oxygen_p1;
    int16_t feat_team_germanium, feat_team_germanium_p1;
    int16_t feat_team_silicon, feat_team_silicon_p1;

    // Cell features
    int16_t feat_remaining_uses, feat_aoe_mask, feat_clipped, feat_collective;

    // Position
    int16_t feat_lp_east, feat_lp_west, feat_lp_north, feat_lp_south;

    // Tags
    int16_t tag_agent, tag_wall, tag_hub, tag_junction, tag_ship;
    int16_t tag_carbon_ext, tag_oxygen_ext, tag_germanium_ext, tag_silicon_ext;
    int16_t tag_aligner_station, tag_scrambler_station, tag_miner_station, tag_scout_station;
    int16_t tag_cogs, tag_clips;

    // Obs dims
    int16_t obs_half_w, obs_half_h;
    int16_t num_tokens, token_dim;
    int16_t inventory_token_base;
};

__constant__ DinkyEnvConfig d_dinky_cfg;

// ---------------------------------------------------------------------------
// Utility functions
// ---------------------------------------------------------------------------

__device__ __forceinline__ int dinky_to_mx(int wx, int map_w) { return wx + map_w / 2; }
__device__ __forceinline__ int dinky_to_my(int wy, int map_h) { return wy + map_h / 2; }
__device__ __forceinline__ int dinky_to_wx(int mx, int map_w) { return mx - map_w / 2; }
__device__ __forceinline__ int dinky_to_wy(int my, int map_h) { return my - map_h / 2; }

__device__ __forceinline__ bool dinky_in_map(int mx, int my, int map_w, int map_h) {
    return mx >= 0 && mx < map_w && my >= 0 && my < map_h;
}

__device__ __forceinline__ int dinky_manhattan(int x1, int y1, int x2, int y2) {
    int dx = x1 - x2; if (dx < 0) dx = -dx;
    int dy = y1 - y2; if (dy < 0) dy = -dy;
    return dx + dy;
}

__device__ __forceinline__ int dinky_dist_sq(int x1, int y1, int x2, int y2) {
    int dx = x1 - x2;
    int dy = y1 - y2;
    return dx * dx + dy * dy;
}

// Seen bitfield
__device__ __forceinline__ bool dinky_is_seen(const DinkyAgentState* s, int mx, int my) {
    int bit = my * s->map_w + mx;
    return (s->seen[bit / 32] >> (bit % 32)) & 1;
}

__device__ __forceinline__ void dinky_set_seen(DinkyAgentState* s, int mx, int my) {
    int bit = my * s->map_w + mx;
    s->seen[bit / 32] |= (1u << (bit % 32));
}

__device__ __forceinline__ void dinky_clear_seen(DinkyAgentState* s, int mx, int my) {
    int bit = my * s->map_w + mx;
    s->seen[bit / 32] &= ~(1u << (bit % 32));
}

// Danger level from aoe_mask (matches dinky dangerLevel)
__device__ __forceinline__ int dinky_danger(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return 1;
    int8_t aoe = s->map[my * s->map_w + mx].aoe_mask;
    if (aoe == 1) return 0;  // friendly
    if (aoe == 2) return 2;  // hostile
    return 1;                // neutral/unknown
}

// Walkability: walls and agents block
__device__ __forceinline__ bool dinky_is_walkable(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return false;
    const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return true;  // unknown = walkable
    if (c->tag == d_dinky_cfg.tag_wall) return false;
    if (c->flags & 2) return false;    // agent there
    return true;
}

// Walkability with danger awareness
__device__ __forceinline__ bool dinky_is_walkable_safe(
    const DinkyAgentState* s, int mx, int my, bool can_traverse_danger
) {
    if (!dinky_is_walkable(s, mx, my)) return false;
    if (!can_traverse_danger && dinky_danger(s, mx, my) == 2) return false;
    return true;
}

// XorShift32 RNG
__device__ __forceinline__ uint32_t dinky_xorshift32(uint32_t* state) {
    uint32_t x = *state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *state = x;
    return x;
}

__device__ __forceinline__ int dinky_rand_range(uint32_t* rng, int lo, int hi) {
    uint32_t r = dinky_xorshift32(rng);
    return lo + (int)(r % (uint32_t)(hi - lo + 1));
}

// Cardinal direction arrays (E, W, N, S)
__device__ constexpr int DINKY_DX[4] = {1, -1, 0, 0};
__device__ constexpr int DINKY_DY[4] = {0, 0, -1, 1};

__device__ __forceinline__ int dinky_delta_to_action(int dx, int dy) {
    if (dx == 1)  return d_dinky_cfg.act_move_east;
    if (dx == -1) return d_dinky_cfg.act_move_west;
    if (dy == -1) return d_dinky_cfg.act_move_north;
    if (dy == 1)  return d_dinky_cfg.act_move_south;
    return d_dinky_cfg.act_noop;
}

// Inventory reconstruction: base + p1 * token_base
__device__ __forceinline__ int dinky_reconstruct_inv(int base, int p1) {
    int b = (base < 0) ? 0 : base;
    int p = (p1 < 0) ? 0 : p1;
    return b + p * d_dinky_cfg.inventory_token_base;
}

// Special cell ops
__device__ DinkySpecialCell* dinky_find_special(DinkyAgentState* s, int mx, int my) {
    for (int i = 0; i < s->num_specials; i++)
        if (s->specials[i].mx == mx && s->specials[i].my == my)
            return &s->specials[i];
    return nullptr;
}

__device__ DinkySpecialCell* dinky_upsert_special(DinkyAgentState* s, int mx, int my) {
    DinkySpecialCell* e = dinky_find_special(s, mx, my);
    if (e) return e;
    if (s->num_specials >= DINKY_MAX_SPECIAL) return nullptr;
    DinkySpecialCell* sc = &s->specials[s->num_specials++];
    *sc = {};
    sc->mx = mx; sc->my = my;
    sc->remaining_uses = -1;
    return sc;
}

// Check if cell has a specific tag
__device__ __forceinline__ bool dinky_has_tag(const DinkyAgentState* s, int mx, int my, int16_t tag_id) {
    if (tag_id <= 0 || !dinky_in_map(mx, my, s->map_w, s->map_h)) return false;
    const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
    return (c->flags & 1) && c->tag == tag_id;
}

// Find nearest cell with given tag
__device__ bool dinky_get_nearby(
    const DinkyAgentState* s, int16_t tag_id,
    int16_t* out_mx, int16_t* out_my
) {
    if (tag_id <= 0) return false;
    int best_dist = INT_MAX;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    bool found = false;
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1) || c->tag != tag_id) continue;
            int d = dinky_manhattan(pmx, pmy, mx, my);
            if (d < best_dist) {
                best_dist = d;
                *out_mx = mx; *out_my = my;
                found = true;
            }
        }
    }
    return found;
}

// Find nearest cell with tag, avoiding hostile territory
__device__ bool dinky_get_nearby_safe(
    const DinkyAgentState* s, int16_t tag_id,
    int16_t* out_mx, int16_t* out_my
) {
    if (tag_id <= 0) return false;
    int best_dist = INT_MAX;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    bool found = false;
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1) || c->tag != tag_id) continue;
            if (dinky_danger(s, mx, my) == 2) continue;
            int d = dinky_manhattan(pmx, pmy, mx, my);
            if (d < best_dist) {
                best_dist = d;
                *out_mx = mx; *out_my = my;
                found = true;
            }
        }
    }
    return found;
}

// Find nearest cell with tag in friendly territory (danger == 0, not clips)
__device__ bool dinky_get_nearby_friendly(
    const DinkyAgentState* s, int16_t tag_id,
    int16_t* out_mx, int16_t* out_my
) {
    if (tag_id <= 0) return false;
    int best_dist = INT_MAX;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    bool found = false;
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1) || c->tag != tag_id) continue;
            if (dinky_danger(s, mx, my) != 0) continue;
            if (c->jflags & 2) continue;  // is_clips
            int d = dinky_manhattan(pmx, pmy, mx, my);
            if (d < best_dist) {
                best_dist = d;
                *out_mx = mx; *out_my = my;
                found = true;
            }
        }
    }
    return found;
}

// Check if adjacent to building
__device__ bool dinky_next_to(const DinkyAgentState* s, int16_t tag_id) {
    if (tag_id <= 0) return false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    for (int d = 0; d < 4; d++) {
        int nx = pmx + DINKY_DX[d], ny = pmy + DINKY_DY[d];
        if (dinky_has_tag(s, nx, ny, tag_id)) return true;
    }
    return false;
}

// Troubled junction ops
__device__ void dinky_add_troubled(DinkyAgentState* s, int16_t mx, int16_t my) {
    // Check if already present
    for (int i = 0; i < s->troubled_count; i++) {
        int idx = (s->troubled_head + i) % DINKY_MAX_TROUBLED;
        if (s->troubled[idx][0] == mx && s->troubled[idx][1] == my) return;
    }
    if (s->troubled_count < DINKY_MAX_TROUBLED) {
        int idx = (s->troubled_head + s->troubled_count) % DINKY_MAX_TROUBLED;
        s->troubled[idx][0] = mx;
        s->troubled[idx][1] = my;
        s->troubled_count++;
    } else {
        // Overwrite oldest
        s->troubled[s->troubled_head][0] = mx;
        s->troubled[s->troubled_head][1] = my;
        s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
    }
}

// Get current rig from self features (computed during obs parsing)
__device__ int dinky_get_rig(int inv_aligner, int inv_scrambler, int inv_miner, int inv_scout) {
    if (inv_aligner > 0) return DINKY_RIG_ALIGNER;
    if (inv_scrambler > 0) return DINKY_RIG_SCRAMBLER;
    if (inv_miner > 0) return DINKY_RIG_MINER;
    if (inv_scout > 0) return DINKY_RIG_SCOUT;
    return DINKY_RIG_NONE;
}

// Tag ID for a station that gives a rig
__device__ int16_t dinky_station_tag_for_rig(int rig) {
    switch (rig) {
        case DINKY_RIG_ALIGNER: return d_dinky_cfg.tag_aligner_station;
        case DINKY_RIG_SCRAMBLER: return d_dinky_cfg.tag_scrambler_station;
        case DINKY_RIG_MINER: return d_dinky_cfg.tag_miner_station;
        case DINKY_RIG_SCOUT: return d_dinky_cfg.tag_scout_station;
        default: return -1;
    }
}
