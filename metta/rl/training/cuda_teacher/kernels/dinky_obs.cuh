#pragma once

#include "dinky_common.cuh"

// ---------------------------------------------------------------------------
// Self features parsed from observation
// ---------------------------------------------------------------------------

struct DinkySelfFeatures {
    int inv_energy, inv_energy_p1;
    int inv_hp, inv_hp_p1;
    int inv_carbon, inv_carbon_p1;
    int inv_oxygen, inv_oxygen_p1;
    int inv_germanium, inv_germanium_p1;
    int inv_silicon, inv_silicon_p1;
    int inv_heart, inv_heart_p1;
    int inv_influence, inv_influence_p1;
    int inv_aligner, inv_aligner_p1;
    int inv_scrambler, inv_scrambler_p1;
    int inv_miner, inv_miner_p1;
    int inv_scout, inv_scout_p1;

    // Team (global tokens)
    int team_carbon, team_carbon_p1;
    int team_oxygen, team_oxygen_p1;
    int team_germanium, team_germanium_p1;
    int team_silicon, team_silicon_p1;

    int last_action;
    int lp_east, lp_west, lp_north, lp_south;
};

__device__ void dinky_init_self(DinkySelfFeatures* sf) {
    sf->inv_energy = -1; sf->inv_energy_p1 = -1;
    sf->inv_hp = -1; sf->inv_hp_p1 = -1;
    sf->inv_carbon = -1; sf->inv_carbon_p1 = -1;
    sf->inv_oxygen = -1; sf->inv_oxygen_p1 = -1;
    sf->inv_germanium = -1; sf->inv_germanium_p1 = -1;
    sf->inv_silicon = -1; sf->inv_silicon_p1 = -1;
    sf->inv_heart = -1; sf->inv_heart_p1 = -1;
    sf->inv_influence = -1; sf->inv_influence_p1 = -1;
    sf->inv_aligner = -1; sf->inv_aligner_p1 = -1;
    sf->inv_scrambler = -1; sf->inv_scrambler_p1 = -1;
    sf->inv_miner = -1; sf->inv_miner_p1 = -1;
    sf->inv_scout = -1; sf->inv_scout_p1 = -1;
    sf->team_carbon = -1; sf->team_carbon_p1 = -1;
    sf->team_oxygen = -1; sf->team_oxygen_p1 = -1;
    sf->team_germanium = -1; sf->team_germanium_p1 = -1;
    sf->team_silicon = -1; sf->team_silicon_p1 = -1;
    sf->last_action = -1;
    sf->lp_east = -1; sf->lp_west = -1;
    sf->lp_north = -1; sf->lp_south = -1;
}

// ---------------------------------------------------------------------------
// Parse a single self/global feature token
// ---------------------------------------------------------------------------

__device__ void dinky_parse_self(DinkySelfFeatures* sf, int feat_id, int value) {
    if (feat_id == d_dinky_cfg.feat_inv_energy)      { sf->inv_energy = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_energy_p1)    { sf->inv_energy_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_hp)           { sf->inv_hp = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_hp_p1)        { sf->inv_hp_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_carbon)       { sf->inv_carbon = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_carbon_p1)    { sf->inv_carbon_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_oxygen)       { sf->inv_oxygen = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_oxygen_p1)    { sf->inv_oxygen_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_germanium)    { sf->inv_germanium = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_germanium_p1) { sf->inv_germanium_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_silicon)      { sf->inv_silicon = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_silicon_p1)   { sf->inv_silicon_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_heart)        { sf->inv_heart = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_heart_p1)     { sf->inv_heart_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_influence)    { sf->inv_influence = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_influence_p1) { sf->inv_influence_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_aligner)      { sf->inv_aligner = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_aligner_p1)   { sf->inv_aligner_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_scrambler)    { sf->inv_scrambler = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_scrambler_p1) { sf->inv_scrambler_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_miner)        { sf->inv_miner = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_miner_p1)     { sf->inv_miner_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_scout)        { sf->inv_scout = value; return; }
    if (feat_id == d_dinky_cfg.feat_inv_scout_p1)     { sf->inv_scout_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_last_action)      { sf->last_action = value; return; }
    if (feat_id == d_dinky_cfg.feat_lp_east)          { sf->lp_east = value; return; }
    if (feat_id == d_dinky_cfg.feat_lp_west)          { sf->lp_west = value; return; }
    if (feat_id == d_dinky_cfg.feat_lp_north)         { sf->lp_north = value; return; }
    if (feat_id == d_dinky_cfg.feat_lp_south)         { sf->lp_south = value; return; }

    // Team inventory (global tokens)
    if (feat_id == d_dinky_cfg.feat_team_carbon)       { sf->team_carbon = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_carbon_p1)    { sf->team_carbon_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_oxygen)       { sf->team_oxygen = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_oxygen_p1)    { sf->team_oxygen_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_germanium)    { sf->team_germanium = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_germanium_p1) { sf->team_germanium_p1 = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_silicon)      { sf->team_silicon = value; return; }
    if (feat_id == d_dinky_cfg.feat_team_silicon_p1)   { sf->team_silicon_p1 = value; return; }
}

// ---------------------------------------------------------------------------
// Reconstruct all inventory values
// ---------------------------------------------------------------------------

__device__ void dinky_reconstruct_self(DinkySelfFeatures* sf) {
    sf->inv_energy = dinky_reconstruct_inv(sf->inv_energy, sf->inv_energy_p1);
    sf->inv_hp = dinky_reconstruct_inv(sf->inv_hp, sf->inv_hp_p1);
    sf->inv_carbon = dinky_reconstruct_inv(sf->inv_carbon, sf->inv_carbon_p1);
    sf->inv_oxygen = dinky_reconstruct_inv(sf->inv_oxygen, sf->inv_oxygen_p1);
    sf->inv_germanium = dinky_reconstruct_inv(sf->inv_germanium, sf->inv_germanium_p1);
    sf->inv_silicon = dinky_reconstruct_inv(sf->inv_silicon, sf->inv_silicon_p1);
    sf->inv_heart = dinky_reconstruct_inv(sf->inv_heart, sf->inv_heart_p1);
    sf->inv_influence = dinky_reconstruct_inv(sf->inv_influence, sf->inv_influence_p1);
    sf->inv_aligner = dinky_reconstruct_inv(sf->inv_aligner, sf->inv_aligner_p1);
    sf->inv_scrambler = dinky_reconstruct_inv(sf->inv_scrambler, sf->inv_scrambler_p1);
    sf->inv_miner = dinky_reconstruct_inv(sf->inv_miner, sf->inv_miner_p1);
    sf->inv_scout = dinky_reconstruct_inv(sf->inv_scout, sf->inv_scout_p1);
    sf->team_carbon = dinky_reconstruct_inv(sf->team_carbon, sf->team_carbon_p1);
    sf->team_oxygen = dinky_reconstruct_inv(sf->team_oxygen, sf->team_oxygen_p1);
    sf->team_germanium = dinky_reconstruct_inv(sf->team_germanium, sf->team_germanium_p1);
    sf->team_silicon = dinky_reconstruct_inv(sf->team_silicon, sf->team_silicon_p1);
}

// ---------------------------------------------------------------------------
// Check if a tag is "special" (needs tracking in specials array)
// ---------------------------------------------------------------------------

__device__ __forceinline__ bool dinky_is_special_tag(int8_t tag) {
    return tag == d_dinky_cfg.tag_hub ||
           tag == d_dinky_cfg.tag_junction ||
           tag == d_dinky_cfg.tag_carbon_ext ||
           tag == d_dinky_cfg.tag_oxygen_ext ||
           tag == d_dinky_cfg.tag_germanium_ext ||
           tag == d_dinky_cfg.tag_silicon_ext ||
           tag == d_dinky_cfg.tag_aligner_station ||
           tag == d_dinky_cfg.tag_scrambler_station ||
           tag == d_dinky_cfg.tag_miner_station ||
           tag == d_dinky_cfg.tag_scout_station;
}

// ---------------------------------------------------------------------------
// Position update from lp features
// ---------------------------------------------------------------------------

__device__ void dinky_update_position(DinkyAgentState* state, const DinkySelfFeatures* sf) {
    if (state->first_step) {
        state->pos_x = 0;
        state->pos_y = 0;
        state->first_step = 0;
    }

    bool has_lp = false;
    int col_offset = 0, row_offset = 0;

    if (sf->lp_east >= 0)  { col_offset += sf->lp_east; has_lp = true; }
    if (sf->lp_west >= 0)  { col_offset -= sf->lp_west; has_lp = true; }
    if (sf->lp_south >= 0) { row_offset += sf->lp_south; has_lp = true; }
    if (sf->lp_north >= 0) { row_offset -= sf->lp_north; has_lp = true; }

    if (has_lp) {
        state->pos_x = (int16_t)col_offset;
        state->pos_y = (int16_t)row_offset;
    } else {
        state->pos_x = 0;
        state->pos_y = 0;
    }
}

__device__ __forceinline__ uint8_t dinky_pack_obs_location(int rel_x, int rel_y, int halfW, int halfH) {
    return (uint8_t)(((rel_y + halfH) << 4) | (rel_x + halfW));
}

__device__ __forceinline__ int dinky_find_local_token_value(
    const uint8_t* obs,
    int num_tokens,
    uint8_t target_loc,
    int target_feat
) {
    if (target_feat < 0) return -1;
    for (int t = 0; t < num_tokens; t++) {
        uint8_t loc_packed = obs[t * 3];
        uint8_t feat_id = obs[t * 3 + 1];
        uint8_t value = obs[t * 3 + 2];
        if (loc_packed == 0xFF && feat_id == 0xFF && value == 0xFF) break;
        if (loc_packed == target_loc && feat_id == (uint8_t)target_feat) return (int)value;
    }
    return -1;
}

__device__ __forceinline__ int dinky_neighbor_territory_label(
    const uint8_t* obs,
    int num_tokens,
    int halfW,
    int halfH,
    int rel_x,
    int rel_y,
    int current_label,
    int neighbor_x,
    int neighbor_y,
    int forward_feat,
    int reverse_feat
) {
    int forward_transition = dinky_find_local_token_value(
        obs, num_tokens, dinky_pack_obs_location(rel_x, rel_y, halfW, halfH), forward_feat
    );
    if (forward_transition >= 0) {
        int from_label = forward_transition / 3;
        int to_label = forward_transition % 3;
        if (from_label == current_label) return to_label;
    }

    int reverse_transition = dinky_find_local_token_value(
        obs, num_tokens, dinky_pack_obs_location(neighbor_x, neighbor_y, halfW, halfH), reverse_feat
    );
    if (reverse_transition >= 0) {
        int from_label = reverse_transition / 3;
        int to_label = reverse_transition % 3;
        if (to_label == current_label) return from_label;
    }

    return current_label;
}

__device__ void dinky_reconstruct_territory(
    const uint8_t* obs,
    int num_tokens,
    DinkyAgentState* state,
    int territory_here
) {
    if (territory_here < 0) return;

    int halfW = d_dinky_cfg.obs_half_w;
    int halfH = d_dinky_cfg.obs_half_h;
    int obsW = halfW * 2 + 1;
    int obsH = halfH * 2 + 1;
    int obsArea = obsW * obsH;
    if (obsArea > CUDA_TEACHER_MAX_OBS_CELLS) return;

    int8_t labels[CUDA_TEACHER_MAX_OBS_CELLS];
    int16_t queue[CUDA_TEACHER_MAX_OBS_CELLS];
    for (int i = 0; i < obsArea; i++) labels[i] = -1;

    int center_idx = halfH * obsW + halfW;
    labels[center_idx] = (int8_t)territory_here;
    int qhead = 0;
    int qtail = 0;
    queue[qtail++] = (int16_t)center_idx;

    const int dx[4] = {0, 0, -1, 1};
    const int dy[4] = {-1, 1, 0, 0};
    const int feat_ids[4] = {
        d_dinky_cfg.feat_territory_north,
        d_dinky_cfg.feat_territory_south,
        d_dinky_cfg.feat_territory_west,
        d_dinky_cfg.feat_territory_east,
    };
    const int reverse_feat_ids[4] = {
        d_dinky_cfg.feat_territory_south,
        d_dinky_cfg.feat_territory_north,
        d_dinky_cfg.feat_territory_east,
        d_dinky_cfg.feat_territory_west,
    };

    while (qhead < qtail) {
        int idx = queue[qhead++];
        int rel_y = idx / obsW - halfH;
        int rel_x = idx % obsW - halfW;
        int current_label = labels[idx];

        for (int dir = 0; dir < 4; dir++) {
            int neighbor_x = rel_x + dx[dir];
            int neighbor_y = rel_y + dy[dir];
            if (!within_obs_shape(neighbor_y, neighbor_x, halfH, halfW)) continue;
            int neighbor_idx = (neighbor_y + halfH) * obsW + (neighbor_x + halfW);
            if (labels[neighbor_idx] != -1) continue;
            labels[neighbor_idx] = (int8_t)dinky_neighbor_territory_label(
                obs,
                num_tokens,
                halfW,
                halfH,
                rel_x,
                rel_y,
                current_label,
                neighbor_x,
                neighbor_y,
                feat_ids[dir],
                reverse_feat_ids[dir]
            );
            queue[qtail++] = (int16_t)neighbor_idx;
        }
    }

    int pmx = dinky_to_mx(state->pos_x, state->map_w);
    int pmy = dinky_to_my(state->pos_y, state->map_h);
    for (int rel_y = -halfH; rel_y <= halfH; rel_y++) {
        for (int rel_x = -halfW; rel_x <= halfW; rel_x++) {
            if (!within_obs_shape(rel_y, rel_x, halfH, halfW)) continue;
            int idx = (rel_y + halfH) * obsW + (rel_x + halfW);
            if (labels[idx] < 0) continue;

            int mx = pmx + rel_x;
            int my = pmy + rel_y;
            if (!dinky_in_map(mx, my, state->map_w, state->map_h)) continue;

            DinkyCellCompact* cell = &state->map[my * state->map_w + mx];
            bool first_cell_token_this_step = (cell->flags & 16) == 0;
            if (first_cell_token_this_step) {
                uint8_t prev_flags = cell->flags & (DINKY_FLAG_PREV_PRESENT | DINKY_FLAG_PREV_TROUBLED);
                cell->tag = -1;
                cell->flags = 1 | 16 | prev_flags;
                cell->jflags = 0;
            } else {
                cell->flags |= (1 | 16);
            }
            cell->territory = labels[idx];
        }
    }
}

// ---------------------------------------------------------------------------
// Full observation parse — updates map, self features, junction tracking
// ---------------------------------------------------------------------------

__device__ void dinky_parse_observations(
    const uint8_t* obs, int num_tokens,
    DinkyAgentState* state, DinkySelfFeatures* sf
) {
    dinky_init_self(sf);

    int halfW = d_dinky_cfg.obs_half_w;
    int halfH = d_dinky_cfg.obs_half_h;
    int pmx = dinky_to_mx(state->pos_x, state->map_w);
    int pmy = dinky_to_my(state->pos_y, state->map_h);
    int territory_here = -1;

    for (int dx = -halfW; dx <= halfW; dx++) {
        for (int dy = -halfH; dy <= halfH; dy++) {
            if (!within_obs_shape(dy, dx, halfH, halfW)) continue;
            int mx = pmx + dx;
            int my = pmy + dy;
            if (!dinky_in_map(mx, my, state->map_w, state->map_h)) continue;

            DinkyCellCompact* cell = &state->map[my * state->map_w + mx];
            if (cell->flags & 1) {
                cell->flags |= DINKY_FLAG_PREV_PRESENT;
            } else {
                cell->flags &= ~DINKY_FLAG_PREV_PRESENT;
            }
            bool prev_troubled = (cell->flags & 1) &&
                cell->tag == d_dinky_cfg.tag_junction &&
                (cell->jflags & DINKY_JFLAG_CLIPS);
            if (prev_troubled) {
                cell->flags |= DINKY_FLAG_PREV_TROUBLED;
            } else {
                cell->flags &= ~DINKY_FLAG_PREV_TROUBLED;
            }
        }
    }

    for (int t = 0; t < num_tokens; t++) {
        uint8_t loc_packed = obs[t * 3];
        uint8_t feat_id    = obs[t * 3 + 1];
        uint8_t value      = obs[t * 3 + 2];

        if (loc_packed == 0xFF && feat_id == 0xFF && value == 0xFF) break;

        if (loc_packed == 0xFE) {
            if (feat_id == d_dinky_cfg.feat_territory_here) {
                territory_here = (int)value;
            } else {
                dinky_parse_self(sf, feat_id, value);
            }
            continue;
        }
        if (loc_packed == 0xFF) continue;

        int rel_y = (int)(loc_packed >> 4) - halfH;
        int rel_x = (int)(loc_packed & 0x0F) - halfW;

        int mx = pmx + rel_x;
        int my = pmy + rel_y;

        if (rel_x == 0 && rel_y == 0) {
            dinky_parse_self(sf, feat_id, value);
        }

        if (!dinky_in_map(mx, my, state->map_w, state->map_h)) continue;

        DinkyCellCompact* cell = &state->map[my * state->map_w + mx];

        bool first_cell_token_this_step = (cell->flags & 16) == 0;
        if (first_cell_token_this_step) {
            uint8_t prev_flags = cell->flags & (DINKY_FLAG_PREV_PRESENT | DINKY_FLAG_PREV_TROUBLED);
            cell->tag = -1;
            cell->flags = 1 | 16 | prev_flags;  // has_data + written
            cell->territory = -1;
            cell->jflags = 0;
        }

        if (feat_id == d_dinky_cfg.feat_tag) {
            cell->tag = (int8_t)value;

            if (dinky_is_special_tag((int8_t)value)) {
                dinky_upsert_special(state, mx, my);
            }
        } else if (feat_id == d_dinky_cfg.feat_group) {
            cell->flags |= (1 | 2 | 16);  // has_data + group + written
        } else if (feat_id == d_dinky_cfg.feat_collective) {
            // collective: 0=clips, 1=cogs
            if (value == 1) cell->jflags |= DINKY_JFLAG_COGS;
            if (value == 0) cell->jflags |= DINKY_JFLAG_CLIPS;
            cell->flags |= 16;
        } else if (feat_id == d_dinky_cfg.feat_clipped) {
            if (value > 0) cell->jflags |= DINKY_JFLAG_CLIPPED;
            cell->flags |= 16;
        } else if (feat_id == d_dinky_cfg.feat_remaining_uses) {
            DinkySpecialCell* sc = dinky_find_special(state, mx, my);
            if (sc) sc->remaining_uses = (int8_t)value;
            cell->flags |= 16;
        } else if (
            (feat_id == d_dinky_cfg.feat_inv_aligner || feat_id == d_dinky_cfg.feat_inv_aligner_p1) && value > 0
        ) {
            cell->jflags |= DINKY_JFLAG_ALIGNER;
            cell->flags |= 16;
        } else if (
            (feat_id == d_dinky_cfg.feat_inv_scrambler || feat_id == d_dinky_cfg.feat_inv_scrambler_p1) && value > 0
        ) {
            cell->jflags |= DINKY_JFLAG_SCRAMBLER;
            cell->flags |= 16;
        } else if (
            (feat_id == d_dinky_cfg.feat_inv_miner || feat_id == d_dinky_cfg.feat_inv_miner_p1) && value > 0
        ) {
            cell->jflags |= DINKY_JFLAG_MINER;
            cell->flags |= 16;
        } else if (
            (feat_id == d_dinky_cfg.feat_inv_scout || feat_id == d_dinky_cfg.feat_inv_scout_p1) && value > 0
        ) {
            cell->jflags |= DINKY_JFLAG_SCOUT;
            cell->flags |= 16;
        } else if (
            (feat_id == d_dinky_cfg.feat_inv_heart || feat_id == d_dinky_cfg.feat_inv_heart_p1) && value > 0
        ) {
            cell->jflags |= DINKY_JFLAG_HEARTS;
            cell->flags |= 16;
        } else {
            cell->flags |= 16;
        }

        // Handle multi-tag cells (cogs/clips tags on junctions)
        if (feat_id == d_dinky_cfg.feat_tag) {
            if (d_dinky_cfg.tag_cogs > 0 && value == (uint8_t)d_dinky_cfg.tag_cogs) {
                cell->jflags |= DINKY_JFLAG_COGS;
            }
            if (d_dinky_cfg.tag_clips > 0 && value == (uint8_t)d_dinky_cfg.tag_clips) {
                cell->jflags |= DINKY_JFLAG_CLIPS;
            }
        }

        dinky_set_seen(state, mx, my);
    }

    dinky_reconstruct_territory(obs, num_tokens, state, territory_here);
    dinky_reconstruct_self(sf);
}

// ---------------------------------------------------------------------------
// Clear stale visible cells
// ---------------------------------------------------------------------------

__device__ void dinky_clear_visible_stale(DinkyAgentState* state) {
    int halfW = d_dinky_cfg.obs_half_w;
    int halfH = d_dinky_cfg.obs_half_h;
    int pmx = dinky_to_mx(state->pos_x, state->map_w);
    int pmy = dinky_to_my(state->pos_y, state->map_h);

    for (int dx = -halfW; dx <= halfW; dx++) {
        for (int dy = -halfH; dy <= halfH; dy++) {
            if (!within_obs_shape(dy, dx, halfH, halfW)) continue;
            int mx = pmx + dx;
            int my = pmy + dy;
            if (!dinky_in_map(mx, my, state->map_w, state->map_h)) continue;

            DinkyCellCompact* cell = &state->map[my * state->map_w + mx];
            bool prev_present = (cell->flags & DINKY_FLAG_PREV_PRESENT) != 0;
            if (cell->flags & 16) {
                cell->flags &= ~16;
            } else {
                // Not written this step — empty
                cell->tag = -1;
                cell->flags = 1 | (cell->flags & (DINKY_FLAG_PREV_PRESENT | DINKY_FLAG_PREV_TROUBLED));  // has_data, no group
                cell->territory = -1;
                cell->jflags = 0;
            }
            if (!prev_present) {
                dinky_insert_map_cell(state, mx, my);
            }
            bool prev_troubled = (cell->flags & DINKY_FLAG_PREV_TROUBLED) != 0;
            bool current_is_junction = (cell->flags & 1) && cell->tag == d_dinky_cfg.tag_junction;
            bool current_clips = current_is_junction && (cell->jflags & DINKY_JFLAG_CLIPS);
            bool current_cogs = current_is_junction && (cell->jflags & DINKY_JFLAG_COGS);
            bool current_no_team = !current_clips && !current_cogs;
            if (current_clips || (prev_troubled && current_no_team)) {
                dinky_add_troubled(state, mx, my);
            }
            cell->flags &= ~(DINKY_FLAG_PREV_PRESENT | DINKY_FLAG_PREV_TROUBLED);
            dinky_set_seen(state, mx, my);
        }
    }
}
