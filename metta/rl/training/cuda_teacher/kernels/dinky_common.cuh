#pragma once

#include <cstdint>
#include <climits>

// ---------------------------------------------------------------------------
// Grid dimensions
// ---------------------------------------------------------------------------
#define DINKY_MAX_SPECIAL 32
#define DINKY_MAX_TROUBLED 4096
#define DINKY_ASTAR_MAX_EXPAND 20000
#define DINKY_HEAP_MAX DINKY_ASTAR_MAX_EXPAND
#define DINKY_BFS_MAX 3000
#define DINKY_MAX_PATH 3584

// ---------------------------------------------------------------------------
// Constants from dinky_agents.nim
// ---------------------------------------------------------------------------
#define DINKY_HEART_MAX 10
#define DINKY_CARGO_MAX 4
#define DINKY_MINER_CARGO_MAX 40
#define DINKY_SPAWN_SHIP_OFFSET 38
#define DINKY_LOW_RESOURCES 10
#define DINKY_JUNCTION_ALIGN_DIST_SQ 225  // 15*15
#define DINKY_HUB_ALIGN_DIST_SQ 625       // 25*25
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
                      // bit 2: unused
                      // bit 3: was_present_before_visible_update
                      // bit 4: written_this_step
                      // bits 5-6: unused
                      // bit 7: previous_visible_clips_junction
    int8_t territory;  // Reconstructed territory labels: -1=unknown, 0=neutral, 1=friendly, 2=hostile
    uint8_t jflags;   // bit 0: is_cogs, bit 1: is_clips, bit 2: is_clipped
                      // bit 3: visible aligner, bit 4: visible scrambler
                      // bit 5: visible miner, bit 6: visible scout
};

#define DINKY_JFLAG_COGS 0x01
#define DINKY_JFLAG_CLIPS 0x02
#define DINKY_JFLAG_CLIPPED 0x04
#define DINKY_JFLAG_ALIGNER 0x08
#define DINKY_JFLAG_SCRAMBLER 0x10
#define DINKY_JFLAG_MINER 0x20
#define DINKY_JFLAG_SCOUT 0x40
#define DINKY_JFLAG_HEARTS 0x80

#define DINKY_FLAG_PREV_PRESENT 0x08
#define DINKY_FLAG_PREV_TROUBLED 0x80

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
    // Persistent Nim-style Table state for exact agent.map.pairs ordering.
    int32_t* map_slots;
    int32_t* map_insert_serial;
    int32_t* map_cell_for_serial;
    int32_t* map_slot_to_cell;
    int32_t map_entry_count;
    int32_t map_table_mask;
    int32_t map_slot_capacity;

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
    int16_t troubled_head, troubled_count;

    // Stuck detection
    int8_t last_actions[8];
    int8_t num_last_actions;

    // Healing
    uint8_t need_heal;

    // First step
    uint8_t first_step;

    // RNG (matches Nim std/random Rand state)
    uint64_t rng_a0;
    uint64_t rng_a1;

    // Cached remaining path as flat map indices, matching Nim's pathTo/followPathIfValid flow.
    int16_t path_head;
    int16_t path_len;
    uint16_t path[DINKY_MAX_PATH];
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
    int16_t feat_remaining_uses;
    int16_t feat_territory_here, feat_territory_north, feat_territory_south;
    int16_t feat_territory_west, feat_territory_east;
    int16_t feat_clipped, feat_collective;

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

__device__ __forceinline__ void dinky_clear_path(DinkyAgentState* s) {
    s->path_head = 0;
    s->path_len = 0;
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

// Danger level from reconstructed territory labels (matches dinky dangerLevel)
__device__ __forceinline__ int dinky_danger(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return 1;
    int8_t territory = s->map[my * s->map_w + mx].territory;
    if (territory == 1) return 0;  // friendly
    if (territory == 2) return 2;  // hostile
    return 1;                // neutral/unknown
}

// Walkability: any tagged object or agent blocks, matching dinky_agents.nim.
// Pathfinding handles tagged objective targets separately via an explicit
// goal-cell exception in dinky_astar.
__device__ __forceinline__ bool dinky_is_walkable(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return false;
    const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return true;  // unknown = walkable
    if (c->tag >= 0) return false;
    if (c->flags & 2) return false;    // agent there
    return true;
}

// RNG parity with Nim std/random (xoroshiro128+)
__device__ __forceinline__ uint64_t dinky_rotl64(uint64_t x, int k) {
    return (x << k) | (x >> (64 - k));
}

__device__ __forceinline__ uint64_t dinky_rng_next(DinkyAgentState* s) {
    uint64_t s0 = s->rng_a0;
    uint64_t s1 = s->rng_a1;
    uint64_t result = s0 + s1;
    s1 ^= s0;
    s->rng_a0 = dinky_rotl64(s0, 55) ^ s1 ^ (s1 << 14);
    s->rng_a1 = dinky_rotl64(s1, 36);
    return result;
}

__device__ __forceinline__ void dinky_rng_skip(DinkyAgentState* s) {
    constexpr uint64_t helper[2] = {0xbeac0467eba5facbuLL, 0xd86b048b86aa9922uLL};
    uint64_t s0 = 0;
    uint64_t s1 = 0;
    for (int i = 0; i < 2; i++) {
        for (int b = 0; b < 64; b++) {
            if ((helper[i] & (uint64_t(1) << b)) != 0) {
                s0 ^= s->rng_a0;
                s1 ^= s->rng_a1;
            }
            (void)dinky_rng_next(s);
        }
    }
    s->rng_a0 = s0;
    s->rng_a1 = s1;
}

__device__ __forceinline__ void dinky_rng_init(DinkyAgentState* s, int64_t seed) {
    constexpr int64_t seed_fallback_0 = INT32_MAX;
    int64_t seeded = seed != 0 ? seed : seed_fallback_0;
    s->rng_a0 = uint64_t(seeded >> 16);
    s->rng_a1 = uint64_t(seeded & 0xffff);
    dinky_rng_skip(s);
    (void)dinky_rng_next(s);
}

__device__ __forceinline__ uint64_t dinky_rand_max(DinkyAgentState* s, uint64_t max) {
    if (max == 0) return 0;
    if (max == UINT64_MAX) return dinky_rng_next(s);

    int iters = 0;
    while (true) {
        uint64_t x = dinky_rng_next(s);
        if (x <= UINT64_MAX - (UINT64_MAX % max) || iters > 20) {
            return x % (max + 1);
        }
        iters++;
    }
}

__device__ __forceinline__ int dinky_rand_range(DinkyAgentState* s, int lo, int hi) {
    return lo + int(dinky_rand_max(s, uint64_t(hi - lo)));
}

__device__ __forceinline__ uint64_t dinky_hi_xor_lo(uint64_t a, uint64_t b) {
    uint64_t a_hi = a >> 32;
    uint64_t a_lo = a & 0xFFFFFFFFull;
    uint64_t b_hi = b >> 32;
    uint64_t b_lo = b & 0xFFFFFFFFull;
    uint64_t r_hh = a_hi * b_hi;
    uint64_t r_hl = a_hi * b_lo;
    uint64_t r_lh = a_lo * b_hi;
    uint64_t r_ll = a_lo * b_lo;
    uint64_t t = r_ll + (r_hl << 32);
    uint64_t carry = t < r_ll ? 1ull : 0ull;
    uint64_t lo = t + (r_lh << 32);
    carry += lo < t ? 1ull : 0ull;
    uint64_t hi = r_hh + (r_hl >> 32) + (r_lh >> 32) + carry;
    return hi ^ lo;
}

__device__ __forceinline__ uint64_t dinky_nim_hash_int(int value) {
    constexpr uint64_t P0 = 0xa0761d6478bd642full;
    constexpr uint64_t P1 = 0xe7037ed1a0b428dbull;
    constexpr uint64_t P58 = 0xeb44accab455d16dull;
    return dinky_hi_xor_lo(dinky_hi_xor_lo(P0, uint64_t(int64_t(value)) ^ P1), P58);
}

__device__ __forceinline__ uint64_t dinky_nim_hash_mix(uint64_t h, uint64_t value) {
    uint64_t res = h + value;
    res += res << 10;
    res ^= res >> 6;
    return res;
}

__device__ __forceinline__ uint64_t dinky_nim_hash_finish(uint64_t h) {
    uint64_t res = h + (h << 3);
    res ^= res >> 11;
    res += res << 15;
    return res;
}

__device__ __forceinline__ uint64_t dinky_nim_hash_location(int wx, int wy) {
    uint64_t h = 0;
    h = dinky_nim_hash_mix(h, dinky_nim_hash_int(wx));
    h = dinky_nim_hash_mix(h, dinky_nim_hash_int(wy));
    return dinky_nim_hash_finish(h);
}

__device__ __forceinline__ int dinky_nim_table_mask_for_count(int entry_count) {
    int slots_needed = entry_count + entry_count / 2 + 4;
    int size = 1;
    while (size < slots_needed) size <<= 1;
    return size - 1;
}

__device__ __forceinline__ int dinky_seen_table_mask(const DinkyAgentState* s) {
    int total_bits = s->map_w * s->map_h;
    int word_count = (total_bits + 31) / 32;
    int seen_count = 0;
    for (int i = 0; i < word_count; i++) {
        seen_count += __popc(s->seen[i]);
    }
    return dinky_nim_table_mask_for_count(seen_count);
}

__device__ __forceinline__ int dinky_map_cell_index(const DinkyAgentState* s, int mx, int my) {
    return my * s->map_w + mx;
}

__device__ __forceinline__ int dinky_map_iteration_slot(const DinkyAgentState* s, int mx, int my) {
    return s->map_slots[dinky_map_cell_index(s, mx, my)];
}

__device__ __forceinline__ int dinky_probe_map_slot(const DinkyAgentState* s, int mx, int my) {
    int slot = int(dinky_nim_hash_location(dinky_to_wx(mx, s->map_w), dinky_to_wy(my, s->map_h)) & uint64_t(s->map_table_mask));
    while (s->map_slot_to_cell[slot] >= 0) {
        slot = (slot + 1) & s->map_table_mask;
    }
    return slot;
}

__device__ void dinky_rebuild_map_slots(DinkyAgentState* s) {
    int table_size = s->map_table_mask + 1;
    for (int slot = 0; slot < table_size; slot++) s->map_slot_to_cell[slot] = -1;
    int total_cells = s->map_w * s->map_h;
    for (int idx = 0; idx < total_cells; idx++) s->map_slots[idx] = -1;
    for (int serial = 0; serial < s->map_entry_count; serial++) {
        int idx = s->map_cell_for_serial[serial];
        int mx = idx % s->map_w;
        int my = idx / s->map_w;
        int slot = dinky_probe_map_slot(s, mx, my);
        s->map_slot_to_cell[slot] = idx;
        s->map_slots[idx] = slot;
    }
}

__device__ void dinky_insert_map_cell(DinkyAgentState* s, int mx, int my) {
    int idx = dinky_map_cell_index(s, mx, my);
    if (s->map_insert_serial[idx] >= 0) return;

    int serial = s->map_entry_count;
    s->map_insert_serial[idx] = serial;
    s->map_cell_for_serial[serial] = idx;
    s->map_entry_count = serial + 1;

    int new_mask = dinky_nim_table_mask_for_count(s->map_entry_count);
    if (new_mask != s->map_table_mask) {
        s->map_table_mask = new_mask;
        dinky_rebuild_map_slots(s);
        return;
    }

    int slot = dinky_probe_map_slot(s, mx, my);
    s->map_slot_to_cell[slot] = idx;
    s->map_slots[idx] = slot;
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

__device__ __forceinline__ int dinky_team_at(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return 0;
    const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
    if (!(c->flags & 1)) return 0;
    if (c->jflags & DINKY_JFLAG_COGS) return DINKY_JFLAG_COGS;
    if (c->jflags & DINKY_JFLAG_CLIPS) return DINKY_JFLAG_CLIPS;
    return 0;
}

__device__ __forceinline__ uint8_t dinky_rig_flag(int rig) {
    switch (rig) {
        case DINKY_RIG_ALIGNER: return DINKY_JFLAG_ALIGNER;
        case DINKY_RIG_SCRAMBLER: return DINKY_JFLAG_SCRAMBLER;
        case DINKY_RIG_MINER: return DINKY_JFLAG_MINER;
        case DINKY_RIG_SCOUT: return DINKY_JFLAG_SCOUT;
        default: return 0;
    }
}

__device__ int dinky_count_visible_rig(const DinkyAgentState* s, int rig) {
    uint8_t rig_flag = dinky_rig_flag(rig);
    if (rig_flag == 0) return 0;

    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int count = 0;
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            if (mx == pmx && my == pmy) continue;
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            bool has_agent = (c->flags & 2) || c->tag == d_dinky_cfg.tag_agent;
            if (!has_agent) continue;
            if (c->jflags & rig_flag) count++;
        }
    }
    return count;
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
