#pragma once

#include "planky_common.cuh"

// ---------------------------------------------------------------------------
// Initialize self features to -1 (not observed)
// ---------------------------------------------------------------------------

__device__ void planky_init_self_features(PlankySelfFeatures* sf) {
    sf->inv_energy = -1; sf->inv_hp = -1; sf->inv_hp_p1 = -1; sf->inv_hp_p2 = -1;
    sf->inv_carbon = -1; sf->inv_carbon_p1 = -1; sf->inv_carbon_p2 = -1;
    sf->inv_oxygen = -1; sf->inv_oxygen_p1 = -1; sf->inv_oxygen_p2 = -1;
    sf->inv_germanium = -1; sf->inv_germanium_p1 = -1; sf->inv_germanium_p2 = -1;
    sf->inv_silicon = -1; sf->inv_silicon_p1 = -1; sf->inv_silicon_p2 = -1;
    sf->inv_heart = -1; sf->inv_heart_p1 = -1; sf->inv_heart_p2 = -1;
    sf->inv_influence = -1;
    sf->inv_miner = -1; sf->inv_scout = -1;
    sf->inv_aligner_gear = -1; sf->inv_scrambler_gear = -1;
    sf->current_vibe = -1;
    sf->last_action = -1;
    sf->lp_east = -1; sf->lp_west = -1;
    sf->lp_north = -1; sf->lp_south = -1;
    // Team inventory
    sf->team_carbon = -1; sf->team_carbon_p1 = -1; sf->team_carbon_p2 = -1;
    sf->team_oxygen = -1; sf->team_oxygen_p1 = -1; sf->team_oxygen_p2 = -1;
    sf->team_germanium = -1; sf->team_germanium_p1 = -1; sf->team_germanium_p2 = -1;
    sf->team_silicon = -1; sf->team_silicon_p1 = -1; sf->team_silicon_p2 = -1;
    sf->team_heart = -1; sf->team_heart_p1 = -1; sf->team_heart_p2 = -1;
    sf->team_influence = -1; sf->team_influence_p1 = -1; sf->team_influence_p2 = -1;
}

// ---------------------------------------------------------------------------
// Parse a single self-feature token
// ---------------------------------------------------------------------------

__device__ void planky_parse_self_feature(PlankySelfFeatures* sf, int feat_id, int value) {
    // Personal inventory
    if (feat_id == d_planky_cfg.feat_inv_energy)       { sf->inv_energy = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_hp)           { sf->inv_hp = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_carbon)       { sf->inv_carbon = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_oxygen)       { sf->inv_oxygen = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_germanium)    { sf->inv_germanium = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_silicon)       { sf->inv_silicon = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_heart)        { sf->inv_heart = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_influence)    { sf->inv_influence = value; return; }
    // Gear
    if (feat_id == d_planky_cfg.feat_inv_miner)        { sf->inv_miner = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_scout)        { sf->inv_scout = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_aligner)      { sf->inv_aligner_gear = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_scrambler)    { sf->inv_scrambler_gear = value; return; }
    // Vibe and last action
    if (feat_id == d_planky_cfg.feat_vibe)             { sf->current_vibe = value; return; }
    if (feat_id == d_planky_cfg.feat_last_action)      { sf->last_action = value; return; }
    // Power features
    if (feat_id == d_planky_cfg.feat_inv_carbon_p1)    { sf->inv_carbon_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_carbon_p2)    { sf->inv_carbon_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_oxygen_p1)    { sf->inv_oxygen_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_oxygen_p2)    { sf->inv_oxygen_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_germanium_p1) { sf->inv_germanium_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_germanium_p2) { sf->inv_germanium_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_silicon_p1)   { sf->inv_silicon_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_silicon_p2)   { sf->inv_silicon_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_heart_p1)     { sf->inv_heart_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_heart_p2)     { sf->inv_heart_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_hp_p1)        { sf->inv_hp_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_inv_hp_p2)        { sf->inv_hp_p2 = value; return; }
    // Position
    if (feat_id == d_planky_cfg.feat_lp_east)          { sf->lp_east = value; return; }
    if (feat_id == d_planky_cfg.feat_lp_west)          { sf->lp_west = value; return; }
    if (feat_id == d_planky_cfg.feat_lp_north)         { sf->lp_north = value; return; }
    if (feat_id == d_planky_cfg.feat_lp_south)         { sf->lp_south = value; return; }
    // Team inventory
    if (feat_id == d_planky_cfg.feat_team_carbon)       { sf->team_carbon = value; return; }
    if (feat_id == d_planky_cfg.feat_team_oxygen)       { sf->team_oxygen = value; return; }
    if (feat_id == d_planky_cfg.feat_team_germanium)    { sf->team_germanium = value; return; }
    if (feat_id == d_planky_cfg.feat_team_silicon)       { sf->team_silicon = value; return; }
    if (feat_id == d_planky_cfg.feat_team_heart)        { sf->team_heart = value; return; }
    if (feat_id == d_planky_cfg.feat_team_influence)    { sf->team_influence = value; return; }
    if (feat_id == d_planky_cfg.feat_team_carbon_p1)    { sf->team_carbon_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_carbon_p2)    { sf->team_carbon_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_oxygen_p1)    { sf->team_oxygen_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_oxygen_p2)    { sf->team_oxygen_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_germanium_p1) { sf->team_germanium_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_germanium_p2) { sf->team_germanium_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_silicon_p1)   { sf->team_silicon_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_silicon_p2)   { sf->team_silicon_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_heart_p1)     { sf->team_heart_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_heart_p2)     { sf->team_heart_p2 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_influence_p1) { sf->team_influence_p1 = value; return; }
    if (feat_id == d_planky_cfg.feat_team_influence_p2) { sf->team_influence_p2 = value; return; }
}

// ---------------------------------------------------------------------------
// Reconstruct self inventory values with power features
// ---------------------------------------------------------------------------

__device__ void planky_reconstruct_self_inventory(PlankySelfFeatures* sf) {
    sf->inv_energy = (sf->inv_energy < 0) ? 0 : sf->inv_energy;
    sf->inv_hp = planky_reconstruct_inv(sf->inv_hp, sf->inv_hp_p1, sf->inv_hp_p2);
    sf->inv_carbon = planky_reconstruct_inv(sf->inv_carbon, sf->inv_carbon_p1, sf->inv_carbon_p2);
    sf->inv_oxygen = planky_reconstruct_inv(sf->inv_oxygen, sf->inv_oxygen_p1, sf->inv_oxygen_p2);
    sf->inv_germanium = planky_reconstruct_inv(sf->inv_germanium, sf->inv_germanium_p1, sf->inv_germanium_p2);
    sf->inv_silicon = planky_reconstruct_inv(sf->inv_silicon, sf->inv_silicon_p1, sf->inv_silicon_p2);
    sf->inv_heart = planky_reconstruct_inv(sf->inv_heart, sf->inv_heart_p1, sf->inv_heart_p2);
    sf->inv_influence = (sf->inv_influence < 0) ? 0 : sf->inv_influence;
    sf->inv_miner = (sf->inv_miner < 0) ? 0 : sf->inv_miner;
    sf->inv_scout = (sf->inv_scout < 0) ? 0 : sf->inv_scout;
    sf->inv_aligner_gear = (sf->inv_aligner_gear < 0) ? 0 : sf->inv_aligner_gear;
    sf->inv_scrambler_gear = (sf->inv_scrambler_gear < 0) ? 0 : sf->inv_scrambler_gear;
    // Team inventory
    sf->team_carbon = planky_reconstruct_inv(sf->team_carbon, sf->team_carbon_p1, sf->team_carbon_p2);
    sf->team_oxygen = planky_reconstruct_inv(sf->team_oxygen, sf->team_oxygen_p1, sf->team_oxygen_p2);
    sf->team_germanium = planky_reconstruct_inv(sf->team_germanium, sf->team_germanium_p1, sf->team_germanium_p2);
    sf->team_silicon = planky_reconstruct_inv(sf->team_silicon, sf->team_silicon_p1, sf->team_silicon_p2);
    sf->team_heart = planky_reconstruct_inv(sf->team_heart, sf->team_heart_p1, sf->team_heart_p2);
    sf->team_influence = planky_reconstruct_inv(sf->team_influence, sf->team_influence_p1, sf->team_influence_p2);
}

// ---------------------------------------------------------------------------
// Derive alignment from clipped and territory labels
// Matches Nim deriveAlignment: team tags > clipped > territory
// ---------------------------------------------------------------------------

__device__ __forceinline__ int8_t planky_derive_alignment(int clipped, int territory) {
    // Note: team:cogs/team:clips tags are handled via tag matching in
    // the entity update code. This function handles the fallback signals.
    if (clipped > 0) return 2;        // clips
    if (territory == 1) return 1;     // cogs
    if (territory == 2) return 2;     // clips
    return 0;                          // none
}

// ---------------------------------------------------------------------------
// Update entity data on a special cell from an observation feature
// ---------------------------------------------------------------------------

__device__ void planky_update_entity_feature(PlankyAgentState* s, int mx, int my,
                                              int feat_id, int value) {
    PlankySpecialCell* sc = planky_find_special(s, mx, my);
    if (!sc) return;

    if (feat_id == d_planky_cfg.feat_remaining_uses) {
        sc->remaining_uses = (int8_t)value;
        return;
    }
    if (feat_id == d_planky_cfg.feat_clipped) {
        // Junctions don't derive alignment from clipped either.
        if (value > 0 && sc->alignment == 0 && s->map[my * s->map_w + mx].tag != d_planky_cfg.tag_junction) {
            sc->alignment = 2;  // clips
        }
        return;
    }

    // Inventory features: accumulate total inventory using base + p1*token_base reconstruction
    if (feat_id == d_planky_cfg.feat_inv_carbon || feat_id == d_planky_cfg.feat_inv_oxygen ||
        feat_id == d_planky_cfg.feat_inv_germanium || feat_id == d_planky_cfg.feat_inv_silicon ||
        feat_id == d_planky_cfg.feat_inv_heart) {
        if (sc->inventory_amount < 0) sc->inventory_amount = 0;
        sc->inventory_amount += value;
        return;
    }
    if (feat_id == d_planky_cfg.feat_inv_carbon_p1 || feat_id == d_planky_cfg.feat_inv_oxygen_p1 ||
        feat_id == d_planky_cfg.feat_inv_germanium_p1 || feat_id == d_planky_cfg.feat_inv_silicon_p1 ||
        feat_id == d_planky_cfg.feat_inv_heart_p1) {
        if (sc->inventory_amount < 0) sc->inventory_amount = 0;
        sc->inventory_amount += value * d_planky_cfg.inventory_token_base;
        return;
    }
}

__device__ __forceinline__ uint8_t planky_pack_obs_location(int rel_x, int rel_y, int halfW, int halfH) {
    return (uint8_t)(((rel_y + halfH) << 4) | (rel_x + halfW));
}

__device__ __forceinline__ int planky_find_local_token_value(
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

__device__ __forceinline__ int planky_neighbor_territory_label(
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
    int forward_transition = planky_find_local_token_value(
        obs, num_tokens, planky_pack_obs_location(rel_x, rel_y, halfW, halfH), forward_feat
    );
    if (forward_transition >= 0) {
        int from_label = forward_transition / 3;
        int to_label = forward_transition % 3;
        if (from_label == current_label) return to_label;
    }

    int reverse_transition = planky_find_local_token_value(
        obs, num_tokens, planky_pack_obs_location(neighbor_x, neighbor_y, halfW, halfH), reverse_feat
    );
    if (reverse_transition >= 0) {
        int from_label = reverse_transition / 3;
        int to_label = reverse_transition % 3;
        if (to_label == current_label) return from_label;
    }

    return current_label;
}

__device__ void planky_apply_territory_alignment(
    const uint8_t* obs,
    int num_tokens,
    PlankyAgentState* state,
    int territory_here
) {
    if (territory_here < 0) return;

    int halfW = d_planky_cfg.obs_half_w;
    int halfH = d_planky_cfg.obs_half_h;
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
        d_planky_cfg.feat_territory_north,
        d_planky_cfg.feat_territory_south,
        d_planky_cfg.feat_territory_west,
        d_planky_cfg.feat_territory_east,
    };
    const int reverse_feat_ids[4] = {
        d_planky_cfg.feat_territory_south,
        d_planky_cfg.feat_territory_north,
        d_planky_cfg.feat_territory_east,
        d_planky_cfg.feat_territory_west,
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
            labels[neighbor_idx] = (int8_t)planky_neighbor_territory_label(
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

    int pmx = to_mx(state->pos_x, state->map_w);
    int pmy = to_my(state->pos_y, state->map_h);
    for (int i = 0; i < state->num_specials; i++) {
        PlankySpecialCell* sc = &state->specials[i];
        if (sc->alignment != 0 || sc->tag == d_planky_cfg.tag_junction) continue;

        int rel_x = sc->mx - pmx;
        int rel_y = sc->my - pmy;
        if (!within_obs_shape(rel_y, rel_x, halfH, halfW)) continue;
        int idx = (rel_y + halfH) * obsW + (rel_x + halfW);
        if (labels[idx] < 0) continue;
        sc->alignment = planky_derive_alignment(0, labels[idx]);
    }
}

// ---------------------------------------------------------------------------
// Full observation parse (writes to map + self features)
// ---------------------------------------------------------------------------

__device__ void planky_parse_observations(
    const uint8_t* obs,
    int num_tokens,
    PlankyAgentState* state,
    PlankySelfFeatures* sf
) {
    planky_init_self_features(sf);
    int territory_here = -1;

    int halfW = d_planky_cfg.obs_half_w;
    int halfH = d_planky_cfg.obs_half_h;
    int pmx = to_mx(state->pos_x, state->map_w);
    int pmy = to_my(state->pos_y, state->map_h);

    for (int t = 0; t < num_tokens; t++) {
        uint8_t loc_packed = obs[t * 3];
        uint8_t feat_id    = obs[t * 3 + 1];
        uint8_t value      = obs[t * 3 + 2];

        if (loc_packed == 0xFF && feat_id == 0xFF && value == 0xFF) break;

        int rel_x, rel_y;

        if (loc_packed == 0xFE) {
            rel_x = 0; rel_y = 0;
        } else if (loc_packed != 0xFF) {
            rel_y = (int)(loc_packed >> 4) - halfH;
            rel_x = (int)(loc_packed & 0x0F) - halfW;
        } else {
            continue;
        }

        // Center cell is self inventory/vibe only — skip map writes (matches Nim).
        if (rel_x == 0 && rel_y == 0) {
            if (loc_packed == 0xFE && feat_id == d_planky_cfg.feat_territory_here) {
                territory_here = (int)value;
                continue;
            }
            planky_parse_self_feature(sf, feat_id, value);
            continue;
        }

        int mx = pmx + rel_x;
        int my = pmy + rel_y;
        if (!in_map(mx, my, state->map_w, state->map_h)) continue;

        CellCompact* cell = &state->map[my * state->map_w + mx];

        if (feat_id == d_planky_cfg.feat_tag) {
            int8_t tag_val = (int8_t)value;
            // team:cogs/team:clips are alignment signals, not primary tags.
            // Don't overwrite the primary tag; set alignment on the special cell.
            if (tag_val == d_planky_cfg.tag_team_cogs || tag_val == d_planky_cfg.tag_team_clips) {
                cell->flags |= (1 | 16);
                // Upsert: team tag may arrive before primary tag
                PlankySpecialCell* sc = planky_upsert_special(state, mx, my);
                if (sc) {
                    sc->alignment = (tag_val == d_planky_cfg.tag_team_cogs) ? 1 : 2;
                    sc->team_tag_alignment = 1;
                }
            } else if (planky_is_special_tag(tag_val) || tag_val == d_planky_cfg.tag_agent ||
                       tag_val == d_planky_cfg.tag_wall) {
                // Only store recognized primary tags (type:* entities).
                // Skip secondary tags (immune, net:*, etc.) that would overwrite.
                cell->tag = tag_val;
                cell->flags |= (1 | 16);  // has_data + written_this_step
                if (planky_is_special_tag(tag_val)) {
                    PlankySpecialCell* sc = planky_upsert_special(state, mx, my);
                    if (sc) {
                        sc->tag = tag_val;
                        // Reset inventory tracking for this step
                        sc->inventory_amount = -1;
                        // Junctions: clear any territory-derived alignment (matches Nim:
                        // territory influence doesn't imply ownership for junctions).
                        // Team tag alignment is preserved.
                        if (tag_val == d_planky_cfg.tag_junction && !sc->team_tag_alignment) {
                            sc->alignment = 0;
                        }
                        // Gear stations (type:c:*) default to cogs-aligned,
                        // but don't override team tag alignment (higher priority).
                        if (sc->alignment == 0 &&
                            (tag_val == d_planky_cfg.tag_miner || tag_val == d_planky_cfg.tag_scout ||
                             tag_val == d_planky_cfg.tag_aligner || tag_val == d_planky_cfg.tag_scrambler)) {
                            sc->alignment = 1;  // cogs
                        }
                    }
                }
            } else {
                // Unknown/secondary tag: still mark cell as having data
                cell->flags |= (1 | 16);
            }
        } else if (feat_id == d_planky_cfg.feat_group) {
            cell->flags |= (1 | 2 | 16);  // has_data + group_present + written_this_step
        } else {
            cell->flags |= 16;
            planky_update_entity_feature(state, mx, my, feat_id, value);
        }

        planky_set_seen(state, mx, my);
    }

    planky_apply_territory_alignment(obs, num_tokens, state, territory_here);
    // Reconstruct full inventory values
    planky_reconstruct_self_inventory(sf);
}

// ---------------------------------------------------------------------------
// Clear stale visible cells (same logic as thinky)
// ---------------------------------------------------------------------------

__device__ void planky_clear_visible_stale(PlankyAgentState* state) {
    int halfW = d_planky_cfg.obs_half_w;
    int halfH = d_planky_cfg.obs_half_h;
    int pmx = to_mx(state->pos_x, state->map_w);
    int pmy = to_my(state->pos_y, state->map_h);

    for (int dy = -halfH; dy <= halfH; dy++) {
        for (int dx = -halfW; dx <= halfW; dx++) {
            if (!within_obs_shape(dy, dx, halfH, halfW)) continue;
            int mx = pmx + dx;
            int my = pmy + dy;
            if (!in_map(mx, my, state->map_w, state->map_h)) continue;

            CellCompact* cell = &state->map[my * state->map_w + mx];
            if (cell->flags & 16) {
                cell->flags &= ~16;
            } else {
                // Not written — cell empty in current view. Clear entity data.
                cell->tag = -1;
                cell->flags = 1;  // has_data=1, group_present=0
                // Remove any special cell at this location (entity gone)
                for (int i = 0; i < state->num_specials; i++) {
                    if (state->specials[i].mx == mx && state->specials[i].my == my) {
                        // Shift last into this slot
                        state->specials[i] = state->specials[state->num_specials - 1];
                        state->num_specials--;
                        break;
                    }
                }
            }
            planky_set_seen(state, mx, my);
        }
    }
}

// ---------------------------------------------------------------------------
// Position update
// ---------------------------------------------------------------------------

__device__ void planky_update_position(PlankyAgentState* state, const PlankySelfFeatures* sf) {
    if (state->first_step) {
        state->pos_x = 0;
        state->pos_y = 0;
        state->first_step = 0;
        return;
    }

    // Nim uses assignment (not accumulation) and has no fallback—absent lp
    // features default to 0, which correctly yields (0,0) when the agent is
    // at spawn (mettagrid omits value-0 tokens).
    int col_offset = 0, row_offset = 0;
    if (sf->lp_east >= 0)  col_offset =  sf->lp_east;
    if (sf->lp_west >= 0)  col_offset = -sf->lp_west;
    if (sf->lp_south >= 0) row_offset =  sf->lp_south;
    if (sf->lp_north >= 0) row_offset = -sf->lp_north;
    state->pos_x = (int16_t)col_offset;
    state->pos_y = (int16_t)row_offset;
}
