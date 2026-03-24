#pragma once

#include "dinky_common.cuh"
#include "dinky_obs.cuh"

// ---------------------------------------------------------------------------
// A* priority queue (min-heap by f-score)
// ---------------------------------------------------------------------------

struct DinkyHeapEntry {
    int16_t mx, my;
    int16_t f;
};

__device__ void dinky_heap_push(DinkyHeapEntry* heap, int* size,
                                int16_t mx, int16_t my, int16_t f) {
    if (*size >= DINKY_HEAP_MAX) return;
    int i = (*size)++;
    heap[i].mx = mx; heap[i].my = my; heap[i].f = f;
    while (i > 0) {
        int parent = (i - 1) / 2;
        if (heap[parent].f <= heap[i].f) break;
        DinkyHeapEntry tmp = heap[i];
        heap[i] = heap[parent];
        heap[parent] = tmp;
        i = parent;
    }
}

__device__ DinkyHeapEntry dinky_heap_pop(DinkyHeapEntry* heap, int* size) {
    DinkyHeapEntry top = heap[0];
    (*size)--;
    if (*size > 0) {
        heap[0] = heap[*size];
        int i = 0;
        while (true) {
            int left = 2 * i + 1, right = 2 * i + 2, smallest = i;
            if (left < *size && heap[left].f < heap[smallest].f) smallest = left;
            if (right < *size && heap[right].f < heap[smallest].f) smallest = right;
            if (smallest == i) break;
            DinkyHeapEntry tmp = heap[i];
            heap[i] = heap[smallest];
            heap[smallest] = tmp;
            i = smallest;
        }
    }
    return top;
}

// ---------------------------------------------------------------------------
// A* with map-bit visited + came_from direction encoding
// ---------------------------------------------------------------------------

// Mark cell as A* visited, store came_from direction in bits 5-6
__device__ __forceinline__ void dinky_astar_mark(DinkyCellCompact* cell, int from_dir) {
    cell->flags |= 4;
    cell->flags = (cell->flags & ~0x60) | ((from_dir & 3) << 5);
}

__device__ __forceinline__ bool dinky_astar_is_marked(const DinkyCellCompact* cell) {
    return cell->flags & 4;
}

__device__ __forceinline__ int dinky_astar_from_dir(const DinkyCellCompact* cell) {
    return (cell->flags >> 5) & 3;
}

// Clear A* marks from touched cells
__device__ void dinky_astar_clear(DinkyAgentState* s,
                                  int16_t (*touched)[2], int num) {
    for (int i = 0; i < num; i++) {
        s->map[touched[i][1] * s->map_w + touched[i][0]].flags &= ~(4 | 0x60);
    }
}

// A* pathfinding with danger awareness
// Returns move action for first step, or -1 if no path
__device__ int dinky_astar(
    DinkyAgentState* state,
    int16_t start_mx, int16_t start_my,
    int16_t target_mx, int16_t target_my,
    bool can_traverse_danger
) {
    if (start_mx == target_mx && start_my == target_my) return -1;
    if (!dinky_in_map(target_mx, target_my, state->map_w, state->map_h)) return -1;

    // Check if target is in danger and we can't traverse
    bool start_in_danger = (dinky_danger(state, start_mx, start_my) == 2);
    if (!can_traverse_danger && dinky_danger(state, target_mx, target_my) == 2
        && !start_in_danger) {
        return -1;
    }

    DinkyHeapEntry heap[DINKY_HEAP_MAX];
    int heap_size = 0;

    // Track touched cells for cleanup
    int16_t touched[DINKY_ASTAR_MAX_EXPAND][2];
    int num_touched = 0;

    int16_t h0 = (int16_t)dinky_manhattan(start_mx, start_my, target_mx, target_my);
    dinky_heap_push(heap, &heap_size, start_mx, start_my, h0);
    dinky_astar_mark(&state->map[start_my * state->map_w + start_mx], 0);
    touched[num_touched][0] = start_mx;
    touched[num_touched][1] = start_my;
    num_touched++;

    int result = -1;
    int expanded = 0;

    while (heap_size > 0 && expanded < DINKY_ASTAR_MAX_EXPAND) {
        DinkyHeapEntry cur = dinky_heap_pop(heap, &heap_size);

        // Skip if already expanded (duplicate in heap)
        // With consistent heuristic, first expansion is optimal
        // But we mark on push, so this shouldn't happen often

        if (cur.mx == target_mx && cur.my == target_my) {
            // Reconstruct first action by walking back
            int16_t cx = target_mx, cy = target_my;
            for (int steps = 0; steps < DINKY_ASTAR_MAX_EXPAND; steps++) {
                int d = dinky_astar_from_dir(&state->map[cy * state->map_w + cx]);
                int16_t px = cx - DINKY_DX[d];
                int16_t py = cy - DINKY_DY[d];
                if (px == start_mx && py == start_my) {
                    result = dinky_delta_to_action(cx - start_mx, cy - start_my);
                    break;
                }
                cx = px; cy = py;
            }
            break;
        }

        expanded++;

        // Current g = f - h (uniform cost, g = number of steps)
        int16_t cur_g = cur.f - (int16_t)dinky_manhattan(cur.mx, cur.my, target_mx, target_my);

        for (int d = 0; d < 4; d++) {
            int nx = cur.mx + DINKY_DX[d];
            int ny = cur.my + DINKY_DY[d];
            if (!dinky_in_map(nx, ny, state->map_w, state->map_h)) continue;

            // Target is always reachable
            bool is_target = (nx == target_mx && ny == target_my);
            if (!is_target) {
                if (!dinky_is_walkable(state, nx, ny)) continue;
                if (!can_traverse_danger && dinky_danger(state, nx, ny) == 2
                    && !start_in_danger) continue;
            }

            DinkyCellCompact* nc = &state->map[ny * state->map_w + nx];
            if (dinky_astar_is_marked(nc)) continue;

            if (num_touched >= DINKY_ASTAR_MAX_EXPAND) continue;

            dinky_astar_mark(nc, d);
            touched[num_touched][0] = (int16_t)nx;
            touched[num_touched][1] = (int16_t)ny;
            num_touched++;

            int16_t tent_g = cur_g + 1;
            int16_t f = tent_g + (int16_t)dinky_manhattan(nx, ny, target_mx, target_my);
            dinky_heap_push(heap, &heap_size, (int16_t)nx, (int16_t)ny, f);
        }
    }

    dinky_astar_clear(state, touched, num_touched);
    return result;
}

// Convenience: A* with implicit start position
__device__ int dinky_path_to(DinkyAgentState* s, int16_t tx, int16_t ty,
                             bool danger = false) {
    bool can_traverse = danger;
    return dinky_astar(s,
        (int16_t)dinky_to_mx(s->pos_x, s->map_w), (int16_t)dinky_to_my(s->pos_y, s->map_h),
        tx, ty, can_traverse);
}

// ---------------------------------------------------------------------------
// BFS exploration — find nearest unseen cell
// ---------------------------------------------------------------------------

__device__ int dinky_explore(DinkyAgentState* s, bool danger) {
    int16_t stack[DINKY_BFS_MAX][2];
    int stack_size = 0;
    int16_t bfs_touched[DINKY_BFS_MAX][2];
    int num_bfs_touched = 0;

    int16_t seed_mx = dinky_to_mx(s->pos_x, s->map_w);
    int16_t seed_my = dinky_to_my(s->pos_y, s->map_h);
    if (!dinky_in_map(seed_mx, seed_my, s->map_w, s->map_h)) return -1;

    stack[0][0] = seed_mx; stack[0][1] = seed_my;
    stack_size = 1;
    s->map[seed_my * s->map_w + seed_mx].flags |= 8;  // BFS mark
    bfs_touched[0][0] = seed_mx; bfs_touched[0][1] = seed_my;
    num_bfs_touched = 1;

    int16_t found_mx = -1, found_my = -1;

    while (stack_size > 0 && num_bfs_touched < DINKY_BFS_MAX) {
        // BFS: pop from front
        stack_size--;
        int16_t cx = stack[0][0], cy = stack[0][1];
        // Shift stack (BFS queue)
        for (int i = 0; i < stack_size; i++) {
            stack[i][0] = stack[i + 1][0];
            stack[i][1] = stack[i + 1][1];
        }

        if (!dinky_is_seen(s, cx, cy)) {
            found_mx = cx; found_my = cy;
            break;
        }

        for (int d = 0; d < 4; d++) {
            int nx = cx + DINKY_DX[d], ny = cy + DINKY_DY[d];
            if (!dinky_in_map(nx, ny, s->map_w, s->map_h)) continue;
            if (s->map[ny * s->map_w + nx].flags & 8) continue;  // already BFS visited
            if (!dinky_is_walkable(s, nx, ny)) continue;
            if (!danger && dinky_danger(s, nx, ny) == 2) continue;
            if (stack_size >= DINKY_BFS_MAX || num_bfs_touched >= DINKY_BFS_MAX) continue;

            s->map[ny * s->map_w + nx].flags |= 8;
            bfs_touched[num_bfs_touched][0] = (int16_t)nx;
            bfs_touched[num_bfs_touched][1] = (int16_t)ny;
            num_bfs_touched++;
            stack[stack_size][0] = (int16_t)nx;
            stack[stack_size][1] = (int16_t)ny;
            stack_size++;
        }
    }

    // Clean up BFS marks
    for (int i = 0; i < num_bfs_touched; i++)
        s->map[bfs_touched[i][1] * s->map_w + bfs_touched[i][0]].flags &= ~8;

    if (found_mx < 0) return -1;

    // A* to the unseen cell
    bool can_traverse = danger;
    return dinky_astar(s,
        (int16_t)dinky_to_mx(s->pos_x, s->map_w), (int16_t)dinky_to_my(s->pos_y, s->map_h),
        found_mx, found_my, can_traverse);
}

// ---------------------------------------------------------------------------
// Stuck prevention — detect oscillation and randomly noop
// ---------------------------------------------------------------------------

__device__ int dinky_unstuck(DinkyAgentState* s, int action) {
    if (s->num_last_actions >= 2) {
        int last1 = s->last_actions[s->num_last_actions - 1];
        int last2 = s->last_actions[s->num_last_actions - 2];

        bool osc = false;
        if (action == d_dinky_cfg.act_move_west && last1 == d_dinky_cfg.act_move_east
            && last2 == d_dinky_cfg.act_move_west) osc = true;
        if (action == d_dinky_cfg.act_move_east && last1 == d_dinky_cfg.act_move_west
            && last2 == d_dinky_cfg.act_move_east) osc = true;
        if (action == d_dinky_cfg.act_move_north && last1 == d_dinky_cfg.act_move_south
            && last2 == d_dinky_cfg.act_move_north) osc = true;
        if (action == d_dinky_cfg.act_move_south && last1 == d_dinky_cfg.act_move_north
            && last2 == d_dinky_cfg.act_move_south) osc = true;

        if (osc && dinky_rand_range(&s->rng_state, 1, 2) == 1)
            action = d_dinky_cfg.act_noop;
    }

    // Record action
    if (s->num_last_actions < 8) {
        s->last_actions[s->num_last_actions++] = (int8_t)action;
    } else {
        for (int i = 0; i < 7; i++) s->last_actions[i] = s->last_actions[i + 1];
        s->last_actions[7] = (int8_t)action;
    }

    return action;
}

// ---------------------------------------------------------------------------
// Find neutral junction near other junctions (for alignment)
// ---------------------------------------------------------------------------

__device__ bool dinky_find_junction_to_align(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;
            if (c->tag != d_dinky_cfg.tag_junction) continue;

            // Skip clipped or already aligned
            if (c->jflags & 4) continue;   // clipped
            if (c->jflags & 1) continue;   // cogs (already ours)
            if (c->jflags & 2) continue;   // clips (enemy)

            // Check if near another junction within radius (bounded window, not full map scan)
            bool near_other = false;
            const int radius = 15;  // sqrt(DINKY_JUNCTION_ALIGN_DIST_SQ)
            int y0 = max(0, my - radius), y1 = min(s->map_h - 1, my + radius);
            int x0 = max(0, mx - radius), x1 = min(s->map_w - 1, mx + radius);
            for (int oy = y0; oy <= y1 && !near_other; oy++) {
                for (int ox = x0; ox <= x1 && !near_other; ox++) {
                    if (ox == mx && oy == my) continue;
                    if (!(s->map[oy * s->map_w + ox].flags & 1)) continue;
                    if (s->map[oy * s->map_w + ox].tag != d_dinky_cfg.tag_junction) continue;
                    if (dinky_dist_sq(mx, my, ox, oy) <= DINKY_JUNCTION_ALIGN_DIST_SQ)
                        near_other = true;
                }
            }
            if (!near_other) continue;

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

// ---------------------------------------------------------------------------
// Find nearest enemy (clips) junction
// ---------------------------------------------------------------------------

__device__ bool dinky_find_enemy_junction(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;
            if (c->tag != d_dinky_cfg.tag_junction) continue;
            if (!(c->jflags & 2)) continue;  // must be clips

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

// ---------------------------------------------------------------------------
// Find friendly junction (cogs) or hub
// ---------------------------------------------------------------------------

__device__ bool dinky_find_friendly_junction(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;

            bool is_junction = (c->tag == d_dinky_cfg.tag_junction);
            bool is_hub = (c->tag == d_dinky_cfg.tag_hub);
            if (!is_junction && !is_hub) continue;

            if (c->jflags & 4) continue;   // clipped
            if (!(c->jflags & 1)) continue; // must be cogs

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

// ---------------------------------------------------------------------------
// Find nearest friendly walkable tile (for healing)
// ---------------------------------------------------------------------------

__device__ bool dinky_find_friendly_tile(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    // Search seen cells for friendly territory
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            if (!dinky_is_seen(s, mx, my)) continue;
            if (dinky_danger(s, mx, my) != 0) continue;
            if (mx != pmx || my != pmy) {
                if (!dinky_is_walkable(s, mx, my)) continue;
            }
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

// ---------------------------------------------------------------------------
// Find nearest extractor for a specific resource
// ---------------------------------------------------------------------------

__device__ bool dinky_find_extractor(
    const DinkyAgentState* s, int16_t tag_id,
    int16_t* out_mx, int16_t* out_my
) {
    if (tag_id <= 0) return false;
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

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

// ---------------------------------------------------------------------------
// Find any extractor (for fallback mining)
// ---------------------------------------------------------------------------

__device__ bool dinky_find_any_extractor(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    int16_t ext_tags[4] = {
        d_dinky_cfg.tag_carbon_ext, d_dinky_cfg.tag_oxygen_ext,
        d_dinky_cfg.tag_germanium_ext, d_dinky_cfg.tag_silicon_ext
    };
    for (int t = 0; t < 4; t++) {
        int16_t tmx, tmy;
        if (dinky_find_extractor(s, ext_tags[t], &tmx, &tmy)) {
            int d = dinky_manhattan(pmx, pmy, tmx, tmy);
            if (d < best_dist) {
                best_dist = d;
                *out_mx = tmx; *out_my = tmy;
                found = true;
            }
        }
    }
    return found;
}

// ---------------------------------------------------------------------------
// Determine lowest global resource and its extractor tag
// ---------------------------------------------------------------------------

__device__ int16_t dinky_lowest_resource_extractor(const DinkySelfFeatures* sf) {
    int tc = sf->team_carbon;
    int to = sf->team_oxygen;
    int tg = sf->team_germanium;
    int ts = sf->team_silicon;

    if (tc <= to && tc <= tg && tc <= ts) return d_dinky_cfg.tag_carbon_ext;
    if (to <= tg && to <= ts)             return d_dinky_cfg.tag_oxygen_ext;
    if (tg <= ts)                         return d_dinky_cfg.tag_germanium_ext;
    return d_dinky_cfg.tag_silicon_ext;
}

// ---------------------------------------------------------------------------
// Can afford hearts (all team resources > 10)
// ---------------------------------------------------------------------------

__device__ bool dinky_can_afford_heart(const DinkySelfFeatures* sf) {
    return sf->team_carbon > 10 &&
           sf->team_oxygen > 10 &&
           sf->team_germanium > 10 &&
           sf->team_silicon > 10;
}

// ---------------------------------------------------------------------------
// Main decision tree
// Faithfully implements dinky_agents.nim step() logic
// ---------------------------------------------------------------------------

__device__ int dinky_decide(
    DinkyAgentState* s, const DinkySelfFeatures* sf, int agent_id
) {
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    int rig = dinky_get_rig(sf->inv_aligner, sf->inv_scrambler,
                            sf->inv_miner, sf->inv_scout);
    bool can_traverse = (rig == DINKY_RIG_SCRAMBLER || rig == DINKY_RIG_ALIGNER);

    int cargo = 0;
    if (sf->inv_carbon > 0) cargo += sf->inv_carbon;
    if (sf->inv_oxygen > 0) cargo += sf->inv_oxygen;
    if (sf->inv_germanium > 0) cargo += sf->inv_germanium;
    if (sf->inv_silicon > 0) cargo += sf->inv_silicon;

    int16_t tx, ty;
    int action;

    // -----------------------------------------------------------------------
    // Setup phase (first SETUP_TIME steps)
    // -----------------------------------------------------------------------
    if (s->step <= DINKY_SETUP_TIME) {
        if (rig != DINKY_RIG_NONE) {
            // Already rigged — stack behind station to wait
            int16_t tag = dinky_station_tag_for_rig(rig);
            if (dinky_get_nearby(s, tag, &tx, &ty)) {
                // Stack at station + (0, 2) offset
                int16_t stack_mx = tx;
                int16_t stack_my = ty + 2;
                if (dinky_in_map(stack_mx, stack_my, s->map_w, s->map_h)) {
                    action = dinky_astar(s, pmx, pmy, stack_mx, stack_my, false);
                    if (action >= 0) return action;
                }
            }
            return d_dinky_cfg.act_noop;
        }

        // Not rigged — discover hub
        if (!s->seen_hub) {
            if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
                s->seen_hub = 1;
                s->hub_mx = tx; s->hub_my = ty;

                // Set key exploration locations (hub-relative)
                int16_t offsets[4][2] = {{-1, 4}, {1, 4}, {3, 4}, {-3, 4}};
                s->num_key_locs = 0;
                for (int i = 0; i < 4; i++) {
                    int16_t kmx = tx + offsets[i][0];
                    int16_t kmy = ty + offsets[i][1];
                    if (dinky_in_map(kmx, kmy, s->map_w, s->map_h) && s->num_key_locs < 8) {
                        s->key_locs[s->num_key_locs][0] = kmx;
                        s->key_locs[s->num_key_locs][1] = kmy;
                        s->num_key_locs++;
                    }
                }

                // Set ship/spawn locations (hub ± SPAWN_SHIP_OFFSET)
                int16_t ship_off[4][2] = {
                    {-DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
                    {-DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
                    {+DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
                    {+DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
                };
                for (int i = 0; i < 4; i++) {
                    s->ship_locs[i][0] = tx + ship_off[i][0];
                    s->ship_locs[i][1] = ty + ship_off[i][1];
                }
                s->ship_idx = 0;
            }
        }

        // Explore key locations
        while (s->num_key_locs > 0) {
            int last = s->num_key_locs - 1;
            int16_t kmx = s->key_locs[last][0];
            int16_t kmy = s->key_locs[last][1];
            if (dinky_in_map(kmx, kmy, s->map_w, s->map_h) && dinky_is_seen(s, kmx, kmy)) {
                s->num_key_locs--;
                continue;
            }
            action = dinky_astar(s, pmx, pmy, kmx, kmy, false);
            if (action >= 0) return action;
            s->num_key_locs--;
        }

        // Pick rig based on setup order
        // Use agent_id to deterministically assign rig
        int rig_idx = agent_id % DINKY_SETUP_ORDER_LEN;
        s->preferred_rig = DINKY_SETUP_ORDER[rig_idx];

        // Go to station for preferred rig
        int16_t station_tag = dinky_station_tag_for_rig(s->preferred_rig);
        if (dinky_get_nearby(s, station_tag, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }

        return d_dinky_cfg.act_noop;
    }

    // -----------------------------------------------------------------------
    // Post-setup: if non-scrambler/non-aligner in enemy territory → flee
    // -----------------------------------------------------------------------
    if (rig != DINKY_RIG_SCRAMBLER && rig != DINKY_RIG_ALIGNER &&
        dinky_danger(s, pmx, pmy) == 2) {
        if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Healing
    // -----------------------------------------------------------------------
    int max_hp = (rig == DINKY_RIG_SCRAMBLER) ? DINKY_MAX_SCRAMBLER_HP : DINKY_MAX_HP;

    if (sf->inv_hp >= max_hp) s->need_heal = 0;

    if (sf->inv_hp < max_hp / 2 || s->need_heal) {
        s->need_heal = 1;
        if (dinky_find_friendly_tile(s, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // If next to hub with cargo → deposit (bump into hub)
    // -----------------------------------------------------------------------
    if (dinky_next_to(s, d_dinky_cfg.tag_hub) && cargo > 0) {
        if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Aligner/Scrambler: take hearts from hub if available
    // -----------------------------------------------------------------------
    bool can_afford = dinky_can_afford_heart(sf);
    if ((rig == DINKY_RIG_ALIGNER || rig == DINKY_RIG_SCRAMBLER) &&
        dinky_next_to(s, d_dinky_cfg.tag_hub) &&
        sf->inv_heart < DINKY_HEART_MAX && can_afford) {
        if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) {
                // Rotate ship target when aligner takes hearts
                if (rig == DINKY_RIG_ALIGNER) {
                    s->ship_idx = (s->ship_idx + 1) % 4;
                }
                return action;
            }
        }
    }

    // -----------------------------------------------------------------------
    // Miner behavior
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_MINER) {
        int16_t ext_tag = dinky_lowest_resource_extractor(sf);

        if (cargo < DINKY_MINER_CARGO_MAX) {
            if (dinky_find_extractor(s, ext_tag, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        if (cargo >= DINKY_MINER_CARGO_MAX) {
            if (dinky_find_friendly_junction(s, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        // Explore to find resources
        action = dinky_explore(s, false);
        if (action >= 0) return action;

        // Fallback: any extractor
        if (dinky_find_any_extractor(s, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }

        // Miner exhausted map → switch to aligner or scrambler
        if (s->step > 3000 && s->preferred_rig == DINKY_RIG_MINER) {
            if (dinky_rand_range(&s->rng_state, 0, 99) < 50) {
                s->preferred_rig = DINKY_RIG_ALIGNER;
            } else {
                s->preferred_rig = DINKY_RIG_SCRAMBLER;
            }
        }
    }

    // -----------------------------------------------------------------------
    // Scrambler behavior
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_SCRAMBLER) {
        // Need hearts → go to hub
        if (sf->inv_heart <= 0 && can_afford) {
            if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        if (sf->inv_heart > 0) {
            // Find enemy junction to scramble
            if (dinky_find_enemy_junction(s, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, true);
                if (action >= 0) return action;
            }

            // Head toward enemy spawn
            int16_t ship_mx = s->ship_locs[s->ship_idx][0];
            int16_t ship_my = s->ship_locs[s->ship_idx][1];
            if (dinky_in_map(ship_mx, ship_my, s->map_w, s->map_h)) {
                action = dinky_astar(s, pmx, pmy, ship_mx, ship_my, true);
                if (action >= 0) return action;
            }
            // Rotate to next ship target
            s->ship_idx = (s->ship_idx + 1) % 4;
        }

        // Explore aggressively (through danger)
        action = dinky_explore(s, true);
        if (action >= 0) return action;

        // Visit troubled junctions
        if (s->troubled_count > 0 && dinky_rand_range(&s->rng_state, 0, 99) < 50) {
            int16_t tmx = s->troubled[s->troubled_head][0];
            int16_t tmy = s->troubled[s->troubled_head][1];
            s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
            s->troubled_count--;
            action = dinky_astar(s, pmx, pmy, tmx, tmy, true);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Aligner behavior
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_ALIGNER) {
        // Need hearts → go to hub
        if (sf->inv_heart <= 0 && can_afford) {
            if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        if (sf->inv_heart > 0) {
            // Find neutral junction near other junctions
            if (dinky_find_junction_to_align(s, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        // Explore to find more junctions
        action = dinky_explore(s, false);
        if (action >= 0) return action;

        // Visit troubled junctions
        if (s->troubled_count > 0 && dinky_rand_range(&s->rng_state, 0, 99) < 50) {
            int16_t tmx = s->troubled[s->troubled_head][0];
            int16_t tmy = s->troubled[s->troubled_head][1];
            s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
            s->troubled_count--;
            action = dinky_astar(s, pmx, pmy, tmx, tmy, false);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // No rig — emergency mining and rig acquisition
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_NONE) {
        // Deposit cargo at friendly junction
        if (cargo >= DINKY_CARGO_MAX) {
            if (dinky_find_friendly_junction(s, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
        }

        // Emergency mining when any resource is critically low
        if (sf->team_carbon < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_carbon_ext, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, false);
            if (action >= 0) return action;
        }
        if (sf->team_oxygen < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_oxygen_ext, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, false);
            if (action >= 0) return action;
        }
        if (sf->team_germanium < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_germanium_ext, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, false);
            if (action >= 0) return action;
        }
        if (sf->team_silicon < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_silicon_ext, &tx, &ty)) {
                action = dinky_astar(s, pmx, pmy, tx, ty, false);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, false);
            if (action >= 0) return action;
        }

        // Go get preferred rig
        int16_t station_tag = dinky_station_tag_for_rig(s->preferred_rig);
        if (dinky_get_nearby(s, station_tag, &tx, &ty)) {
            action = dinky_astar(s, pmx, pmy, tx, ty, false);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Fallback: explore
    // -----------------------------------------------------------------------
    action = dinky_explore(s, can_traverse);
    if (action >= 0) return action;

    // Last resort: go to hub
    if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
        action = dinky_astar(s, pmx, pmy, tx, ty, false);
        if (action >= 0) return action;
    }

    return d_dinky_cfg.act_noop;
}
