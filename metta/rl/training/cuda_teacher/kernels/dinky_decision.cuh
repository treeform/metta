#pragma once

#include "dinky_common.cuh"
#include "dinky_obs.cuh"

// ---------------------------------------------------------------------------
// A* priority queue (min-heap by f-score)
// ---------------------------------------------------------------------------

struct DinkyHeapEntry {
    uint8_t mx, my;
    int16_t f;
    int16_t g;
};

__device__ __forceinline__ bool dinky_heap_less(const DinkyHeapEntry& lhs, const DinkyHeapEntry& rhs) {
    if (lhs.f != rhs.f) return lhs.f < rhs.f;
    if (lhs.mx != rhs.mx) return lhs.mx < rhs.mx;
    return lhs.my < rhs.my;
}

__device__ void dinky_heap_push(DinkyHeapEntry* heap, int* size,
                                uint8_t mx, uint8_t my, int16_t f, int16_t g) {
    if (*size >= DINKY_HEAP_MAX) return;
    int i = (*size)++;
    heap[i].mx = mx; heap[i].my = my; heap[i].f = f; heap[i].g = g;
    while (i > 0) {
        int parent = (i - 1) / 2;
        if (!dinky_heap_less(heap[i], heap[parent])) break;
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
            if (left < *size && dinky_heap_less(heap[left], heap[smallest])) smallest = left;
            if (right < *size && dinky_heap_less(heap[right], heap[smallest])) smallest = right;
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
// A* scratch metadata (dedicated buffer, not map flags)
// ---------------------------------------------------------------------------

constexpr uint8_t DINKY_ASTAR_UNSEEN = 0xFF;
constexpr uint8_t DINKY_ASTAR_CLOSED = 0x80;

__device__ __forceinline__ void dinky_astar_set_from_dir(uint8_t* meta, int from_dir) {
    *meta = (uint8_t)(from_dir & 3);
}

__device__ __forceinline__ void dinky_astar_mark_closed(uint8_t* meta) {
    *meta |= DINKY_ASTAR_CLOSED;
}

__device__ __forceinline__ bool dinky_astar_is_closed(uint8_t meta) {
    return meta != DINKY_ASTAR_UNSEEN && (meta & DINKY_ASTAR_CLOSED) != 0;
}

__device__ __forceinline__ int dinky_astar_from_dir(uint8_t meta) {
    return meta & 3;
}

__device__ void dinky_astar_clear(DinkyAgentState* s, int16_t* gscore, uint8_t* meta,
                                  uint8_t (*touched)[2], int num) {
    for (int i = 0; i < num; i++) {
        int idx = int(touched[i][1]) * s->map_w + int(touched[i][0]);
        gscore[idx] = INT16_MAX;
        meta[idx] = DINKY_ASTAR_UNSEEN;
    }
}

// A* pathfinding with danger awareness
// Returns move action for first step, or -1 if no path
__device__ int dinky_astar(
    DinkyAgentState* state,
    int16_t* gscore,
    uint8_t* meta,
    int16_t start_mx, int16_t start_my,
    int16_t target_mx, int16_t target_my,
    bool can_traverse_danger,
    DinkyHeapEntry* heap,
    uint8_t (*touched)[2],
    bool cache_path = false
) {
    if (start_mx == target_mx && start_my == target_my) return -1;
    if (!dinky_in_map(target_mx, target_my, state->map_w, state->map_h)) return -1;

    // Check if target is in danger and we can't traverse
    bool start_in_danger = (dinky_danger(state, start_mx, start_my) == 2);
    if (!can_traverse_danger && dinky_danger(state, target_mx, target_my) == 2
        && !start_in_danger) {
        return -1;
    }

    int heap_size = 0;
    int num_touched = 0;

    int16_t h0 = (int16_t)dinky_manhattan(start_mx, start_my, target_mx, target_my);
    int start_idx = start_my * state->map_w + start_mx;
    gscore[start_idx] = 0;
    meta[start_idx] = 0;
    dinky_heap_push(heap, &heap_size, (uint8_t)start_mx, (uint8_t)start_my, h0, 0);
    touched[num_touched][0] = (uint8_t)start_mx;
    touched[num_touched][1] = (uint8_t)start_my;
    num_touched++;

    int result = -1;
    int expanded = 0;

    while (heap_size > 0 && expanded < DINKY_ASTAR_MAX_EXPAND) {
        DinkyHeapEntry cur = dinky_heap_pop(heap, &heap_size);

        int cur_idx = cur.my * state->map_w + cur.mx;
        uint8_t* cur_meta = &meta[cur_idx];
        if (dinky_astar_is_closed(*cur_meta)) continue;
        if (cur.g != gscore[cur_idx]) continue;
        dinky_astar_mark_closed(cur_meta);

        if (cur.mx == target_mx && cur.my == target_my) {
            if (cache_path) {
                dinky_clear_path(state);

                int16_t cx = target_mx;
                int16_t cy = target_my;
                while ((cx != start_mx || cy != start_my) && state->path_len < DINKY_MAX_PATH) {
                    int idx = cy * state->map_w + cx;
                    state->path[state->path_len] = (uint16_t)idx;
                    state->path_len++;

                    int d = dinky_astar_from_dir(meta[idx]);
                    cx -= DINKY_DX[d];
                    cy -= DINKY_DY[d];
                }

                if (state->path_len > 0 && cx == start_mx && cy == start_my) {
                    for (int i = 0, j = state->path_len - 1; i < j; i++, j--) {
                        uint16_t tmp = state->path[i];
                        state->path[i] = state->path[j];
                        state->path[j] = tmp;
                    }

                    int next_idx = state->path[0];
                    int next_mx = next_idx % state->map_w;
                    int next_my = next_idx / state->map_w;
                    result = dinky_delta_to_action(next_mx - start_mx, next_my - start_my);
                } else {
                    dinky_clear_path(state);
                }
            } else {
                // Reconstruct first action by walking back
                int16_t cx = target_mx, cy = target_my;
                for (int steps = 0; steps < DINKY_ASTAR_MAX_EXPAND; steps++) {
                    int d = dinky_astar_from_dir(meta[cy * state->map_w + cx]);
                    int16_t px = cx - DINKY_DX[d];
                    int16_t py = cy - DINKY_DY[d];
                    if (px == start_mx && py == start_my) {
                        result = dinky_delta_to_action(cx - start_mx, cy - start_my);
                        break;
                    }
                    cx = px; cy = py;
                }
            }
            break;
        }

        expanded++;

        for (int d = 0; d < 4; d++) {
            int nx = cur.mx + DINKY_DX[d];
            int ny = cur.my + DINKY_DY[d];
            if (!dinky_in_map(nx, ny, state->map_w, state->map_h)) continue;

            // Target cells bypass dinky_is_walkable so tagged objectives remain
            // pathable even though known tagged objects block intermediate cells.
            bool is_target = (nx == target_mx && ny == target_my);
            if (!is_target) {
                if (!dinky_is_walkable(state, nx, ny)) continue;
                if (!can_traverse_danger && dinky_danger(state, nx, ny) == 2
                    && !start_in_danger) continue;
            }

            int nidx = ny * state->map_w + nx;
            uint8_t* nmeta = &meta[nidx];
            if (dinky_astar_is_closed(*nmeta)) continue;
            int16_t tent_g = cur.g + 1;
            if (tent_g >= gscore[nidx]) continue;

            if (*nmeta == DINKY_ASTAR_UNSEEN) {
                if (num_touched >= DINKY_ASTAR_MAX_EXPAND) continue;
                touched[num_touched][0] = (uint8_t)nx;
                touched[num_touched][1] = (uint8_t)ny;
                num_touched++;
            }

            gscore[nidx] = tent_g;
            dinky_astar_set_from_dir(nmeta, d);
            int16_t f = tent_g + (int16_t)dinky_manhattan(nx, ny, target_mx, target_my);
            dinky_heap_push(heap, &heap_size, (uint8_t)nx, (uint8_t)ny, f, tent_g);
        }
    }

    dinky_astar_clear(state, gscore, meta, touched, num_touched);
    return result;
}

__device__ __forceinline__ bool dinky_is_blocked_for_path_step(const DinkyAgentState* s, int mx, int my) {
    if (!dinky_in_map(mx, my, s->map_w, s->map_h)) return false;
    const DinkyCellCompact* cell = &s->map[my * s->map_w + mx];
    return (cell->flags & 2) || cell->tag == d_dinky_cfg.tag_agent;
}

__device__ int dinky_follow_path_if_valid(DinkyAgentState* s) {
    if (s->path_len <= 0) return -1;

    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int next_idx = s->path[s->path_head];
    int next_mx = next_idx % s->map_w;
    int next_my = next_idx / s->map_w;

    if (dinky_manhattan(pmx, pmy, next_mx, next_my) != 1) {
        dinky_clear_path(s);
        return -1;
    }
    if (dinky_is_blocked_for_path_step(s, next_mx, next_my)) {
        dinky_clear_path(s);
        return -1;
    }

    s->path_head++;
    s->path_len--;
    if (s->path_len == 0) s->path_head = 0;
    return dinky_delta_to_action(next_mx - pmx, next_my - pmy);
}

// Convenience: cached pathTo with implicit start position
__device__ int dinky_path_to(DinkyAgentState* s, int16_t* gscore, uint8_t* meta, int16_t tx, int16_t ty,
                             bool can_traverse_danger, DinkyHeapEntry* heap, uint8_t (*touched)[2]) {
    dinky_clear_path(s);
    return dinky_astar(s,
        gscore,
        meta,
        (int16_t)dinky_to_mx(s->pos_x, s->map_w), (int16_t)dinky_to_my(s->pos_y, s->map_h),
        tx, ty, can_traverse_danger, heap, touched, true);
}

__device__ int dinky_path_to_no_cache(
    DinkyAgentState* s,
    int16_t* gscore,
    uint8_t* meta,
    int16_t tx,
    int16_t ty,
    bool can_traverse_danger,
    DinkyHeapEntry* heap,
    uint8_t (*touched)[2]
) {
    return dinky_astar(s,
        gscore,
        meta,
        (int16_t)dinky_to_mx(s->pos_x, s->map_w), (int16_t)dinky_to_my(s->pos_y, s->map_h),
        tx, ty, can_traverse_danger, heap, touched, false);
}

// ---------------------------------------------------------------------------
// BFS exploration — find nearest unseen cell
// ---------------------------------------------------------------------------

__device__ int dinky_explore(
    DinkyAgentState* s,
    int16_t* gscore,
    uint8_t* meta,
    bool can_traverse_danger,
    DinkyHeapEntry* heap,
    uint8_t (*touched)[2],
    uint8_t (*queue)[2]
) {
    int queue_head = 0;
    int queue_tail = 0;
    int visited_count = 0;

    int16_t seed_mx = dinky_to_mx(s->pos_x, s->map_w);
    int16_t seed_my = dinky_to_my(s->pos_y, s->map_h);
    if (!dinky_in_map(seed_mx, seed_my, s->map_w, s->map_h)) return -1;

    queue[queue_tail][0] = (uint8_t)seed_mx;
    queue[queue_tail][1] = (uint8_t)seed_my;
    queue_tail++;
    visited_count++;
    s->map[seed_my * s->map_w + seed_mx].flags |= 8;  // BFS mark

    int16_t found_mx = -1, found_my = -1;

    while (queue_head < queue_tail) {
        if (visited_count > DINKY_BFS_MAX) break;

        int16_t cx = queue[queue_head][0], cy = queue[queue_head][1];
        queue_head++;

        if (!dinky_is_seen(s, cx, cy)) {
            found_mx = cx; found_my = cy;
            break;
        }

        for (int d = 0; d < 4; d++) {
            int nx = cx + DINKY_DX[d], ny = cy + DINKY_DY[d];
            if (!dinky_in_map(nx, ny, s->map_w, s->map_h)) continue;
            if (s->map[ny * s->map_w + nx].flags & 8) continue;  // already BFS visited
            if (!dinky_is_walkable(s, nx, ny)) continue;
            if (queue_tail >= DINKY_BFS_MAX + 1) continue;

            s->map[ny * s->map_w + nx].flags |= 8;
            queue[queue_tail][0] = (uint8_t)nx;
            queue[queue_tail][1] = (uint8_t)ny;
            queue_tail++;
            visited_count++;
        }
    }

    // Clean up BFS marks
    for (int i = 0; i < queue_tail; i++)
        s->map[int(queue[i][1]) * s->map_w + int(queue[i][0])].flags &= ~8;

    if (found_mx < 0) return -1;

    return dinky_path_to(s, gscore, meta, found_mx, found_my, can_traverse_danger, heap, touched);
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

        if (osc && dinky_rand_range(s, 1, 2) == 1)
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
    if (d_dinky_cfg.tag_junction <= 0) return false;
    int best_dist = INT_MAX;
    uint64_t best_slot = UINT64_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int agent_team = dinky_team_at(s, pmx, pmy);
    if (agent_team == 0) return false;

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;
            if (c->tag != d_dinky_cfg.tag_junction) continue;

            // Skip clipped or already aligned
            if (c->jflags & DINKY_JFLAG_CLIPPED) continue;
            if (dinky_team_at(s, mx, my) != 0) continue;

            bool near_friendly_anchor = false;
            const int radius = 25;
            int y0 = max(0, my - radius), y1 = min(s->map_h - 1, my + radius);
            int x0 = max(0, mx - radius), x1 = min(s->map_w - 1, mx + radius);
            for (int oy = y0; oy <= y1 && !near_friendly_anchor; oy++) {
                for (int ox = x0; ox <= x1 && !near_friendly_anchor; ox++) {
                    if (ox == mx && oy == my) continue;
                    const DinkyCellCompact* other = &s->map[oy * s->map_w + ox];
                    if (!(other->flags & 1)) continue;
                    bool is_junction = other->tag == d_dinky_cfg.tag_junction;
                    bool is_hub = other->tag == d_dinky_cfg.tag_hub;
                    if (!is_junction && !is_hub) continue;
                    if (other->jflags & DINKY_JFLAG_CLIPPED) continue;
                    if (dinky_team_at(s, ox, oy) != agent_team) continue;
                    int max_dist_sq = is_hub ? DINKY_HUB_ALIGN_DIST_SQ : DINKY_JUNCTION_ALIGN_DIST_SQ;
                    if (dinky_dist_sq(mx, my, ox, oy) <= max_dist_sq) near_friendly_anchor = true;
                }
            }
            if (!near_friendly_anchor) continue;

            int d = dinky_manhattan(pmx, pmy, mx, my);
            uint64_t slot = uint64_t(dinky_map_iteration_slot(s, mx, my));
            if (d < best_dist || (d == best_dist && slot < best_slot)) {
                best_dist = d;
                best_slot = slot;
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
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int agent_team = dinky_team_at(s, pmx, pmy);
    int best_visible_dist = INT_MAX;
    uint64_t best_visible_slot = UINT64_MAX;
    int16_t best_visible_mx = -1;
    int16_t best_visible_my = -1;
    int best_remembered_dist = INT_MAX;
    uint64_t best_remembered_slot = UINT64_MAX;
    int16_t best_remembered_mx = -1;
    int16_t best_remembered_my = -1;
    bool found_visible = false;
    bool found_remembered = false;

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;
            if (c->tag != d_dinky_cfg.tag_junction) continue;

            int d = dinky_manhattan(pmx, pmy, mx, my);
            int junction_team = dinky_team_at(s, mx, my);
            bool is_enemy_team = junction_team != 0 && (agent_team == 0 || junction_team != agent_team);
            if (!(c->jflags & DINKY_JFLAG_CLIPPED) && !is_enemy_team) continue;

            uint64_t slot = uint64_t(dinky_map_iteration_slot(s, mx, my));
            int row_offset = mx - pmx;
            int col_offset = my - pmy;
            int row_radius = d_dinky_cfg.obs_half_h;
            int col_radius = d_dinky_cfg.obs_half_w;
            bool visible =
                row_offset >= -row_radius && row_offset <= row_radius &&
                col_offset >= -col_radius && col_offset <= col_radius &&
                within_obs_shape(row_offset, col_offset, row_radius, col_radius);
            if (visible) {
                if (d < best_visible_dist || (d == best_visible_dist && slot < best_visible_slot)) {
                    best_visible_dist = d;
                    best_visible_slot = slot;
                    best_visible_mx = (int16_t)mx;
                    best_visible_my = (int16_t)my;
                    found_visible = true;
                }
            } else if (d < best_remembered_dist || (d == best_remembered_dist && slot < best_remembered_slot)) {
                best_remembered_dist = d;
                best_remembered_slot = slot;
                best_remembered_mx = (int16_t)mx;
                best_remembered_my = (int16_t)my;
                found_remembered = true;
            }
        }
    }

    if (found_visible) {
        *out_mx = best_visible_mx;
        *out_my = best_visible_my;
        return true;
    }
    if (found_remembered) {
        *out_mx = best_remembered_mx;
        *out_my = best_remembered_my;
        return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// Find friendly junction (cogs) or hub
// ---------------------------------------------------------------------------

__device__ bool dinky_find_friendly_junction(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    uint64_t best_slot = UINT64_MAX;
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

            if (c->jflags & DINKY_JFLAG_CLIPPED) continue;
            if (!(c->jflags & DINKY_JFLAG_COGS)) continue;

            int d = dinky_manhattan(pmx, pmy, mx, my);
            uint64_t slot = uint64_t(dinky_map_iteration_slot(s, mx, my));
            if (d < best_dist || (d == best_dist && slot < best_slot)) {
                best_dist = d;
                best_slot = slot;
                *out_mx = mx; *out_my = my;
                found = true;
            }
        }
    }
    return found;
}

__device__ bool dinky_find_friendly_dropoff(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    if (d_dinky_cfg.tag_junction <= 0 && d_dinky_cfg.tag_hub <= 0) return false;

    int best_dist = INT_MAX;
    uint64_t best_slot = UINT64_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int agent_team = dinky_team_at(s, pmx, pmy);

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1)) continue;
            bool is_junction = d_dinky_cfg.tag_junction > 0 && c->tag == d_dinky_cfg.tag_junction;
            bool is_hub = d_dinky_cfg.tag_hub > 0 && c->tag == d_dinky_cfg.tag_hub;
            if (!is_junction && !is_hub) continue;
            if (dinky_team_at(s, mx, my) != agent_team) continue;
            int d = dinky_manhattan(pmx, pmy, mx, my);
            uint64_t slot = uint64_t(dinky_map_iteration_slot(s, mx, my));
            if (d < best_dist || (d == best_dist && slot < best_slot)) {
                best_dist = d;
                best_slot = slot;
                *out_mx = mx;
                *out_my = my;
                found = true;
            }
        }
    }

    if (found || agent_team == 0) return found;
    return dinky_find_friendly_junction(s, out_mx, out_my);
}

__device__ bool dinky_get_random_junction(
    DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    if (d_dinky_cfg.tag_junction <= 0) return false;

    int junction_count = 0;
    for (int slot = 0; slot <= s->map_table_mask; slot++) {
        int idx = s->map_slot_to_cell[slot];
        if (idx < 0) continue;
        const DinkyCellCompact* c = &s->map[idx];
        if (c->tag == d_dinky_cfg.tag_junction) junction_count++;
    }
    if (junction_count == 0) return false;

    int target_index = dinky_rand_range(s, 0, junction_count - 1);
    int seen = 0;
    for (int slot = 0; slot <= s->map_table_mask; slot++) {
        int idx = s->map_slot_to_cell[slot];
        if (idx < 0) continue;
        const DinkyCellCompact* c = &s->map[idx];
        if (c->tag != d_dinky_cfg.tag_junction) continue;
        if (seen == target_index) {
            *out_mx = int16_t(idx % s->map_w);
            *out_my = int16_t(idx / s->map_w);
            return true;
        }
        seen++;
    }
    return false;
}

// ---------------------------------------------------------------------------
// Find nearest friendly walkable tile (for healing)
// ---------------------------------------------------------------------------

__device__ bool dinky_find_friendly_tile(
    const DinkyAgentState* s,
    int16_t* out_mx, int16_t* out_my
) {
    int best_dist = INT_MAX;
    uint64_t best_slot = UINT64_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);
    int seen_mask = dinky_seen_table_mask(s);

    // Nim iterates `agent.seen.items` in HashSet slot order, not row-major order.
    // Match that order for equal-distance healing targets.
    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            if (!dinky_is_seen(s, mx, my)) continue;
            if (dinky_danger(s, mx, my) != 0) continue;
            if (mx != pmx || my != pmy) {
                if (!dinky_is_walkable(s, mx, my)) continue;
            }
            int d = dinky_manhattan(pmx, pmy, mx, my);
            uint64_t slot = dinky_nim_hash_location(
                dinky_to_wx(mx, s->map_w),
                dinky_to_wy(my, s->map_h)
            ) & uint64_t(seen_mask);
            if (d < best_dist || (d == best_dist && slot < best_slot)) {
                best_dist = d;
                best_slot = slot;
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
    uint64_t best_slot = UINT64_MAX;
    bool found = false;
    int pmx = dinky_to_mx(s->pos_x, s->map_w);
    int pmy = dinky_to_my(s->pos_y, s->map_h);

    for (int my = 0; my < s->map_h; my++) {
        for (int mx = 0; mx < s->map_w; mx++) {
            const DinkyCellCompact* c = &s->map[my * s->map_w + mx];
            if (!(c->flags & 1) || c->tag != tag_id) continue;
            if (dinky_danger(s, mx, my) == 2) continue;
            int d = dinky_manhattan(pmx, pmy, mx, my);
            uint64_t slot = uint64_t(dinky_map_iteration_slot(s, mx, my));
            if (d < best_dist || (d == best_dist && slot < best_slot)) {
                best_dist = d;
                best_slot = slot;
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

    if (tc < to && tc < tg && tc < ts) return d_dinky_cfg.tag_carbon_ext;
    if (to < tg && to < ts)             return d_dinky_cfg.tag_oxygen_ext;
    if (tg < ts)                        return d_dinky_cfg.tag_germanium_ext;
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

__device__ int dinky_heart_carry_limit(const DinkyAgentState* s, int rig) {
    if (rig == DINKY_RIG_SCRAMBLER) {
        if (s->step < 100) return 0;
        if (s->step < 500) return 1;
        return DINKY_HEART_MAX;
    }
    if (rig == DINKY_RIG_ALIGNER) {
        if (s->step < 100) return 1;
        if (s->step < 300) return 3;
        return DINKY_HEART_MAX;
    }
    return 0;
}

__device__ bool dinky_hearts_available(const DinkyAgentState* s, int16_t hub_mx, int16_t hub_my, bool can_afford) {
    if (can_afford) return true;
    if (!dinky_in_map(hub_mx, hub_my, s->map_w, s->map_h)) return false;
    return (s->map[hub_my * s->map_w + hub_mx].jflags & DINKY_JFLAG_HEARTS) != 0;
}

// ---------------------------------------------------------------------------
// Main decision tree
// Faithfully implements dinky_agents.nim step() logic
// ---------------------------------------------------------------------------

__device__ int dinky_decide(
    DinkyAgentState* s,
    const DinkySelfFeatures* sf,
    int agent_id,
    int16_t* gscore,
    uint8_t* meta,
    DinkyHeapEntry* heap,
    uint8_t (*touched)[2],
    uint8_t (*queue)[2]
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
        int visible_aligners = dinky_count_visible_rig(s, DINKY_RIG_ALIGNER);
        int visible_scramblers = dinky_count_visible_rig(s, DINKY_RIG_SCRAMBLER);
        int visible_miners = dinky_count_visible_rig(s, DINKY_RIG_MINER);

        if (rig != DINKY_RIG_NONE &&
            1 + visible_aligners + visible_scramblers + visible_miners < DINKY_SETUP_ORDER_LEN) {
            // Rigged cogs wait during drafting. Only aligners/scramblers/miners
            // stack behind their station; scouts and any other rigs just noop.
            int16_t tag = -1;
            if (rig == DINKY_RIG_ALIGNER || rig == DINKY_RIG_SCRAMBLER || rig == DINKY_RIG_MINER) {
                tag = dinky_station_tag_for_rig(rig);
            }
            if (tag >= 0 && dinky_get_nearby(s, tag, &tx, &ty)) {
                int16_t stack_mx = tx;
                int16_t stack_my = ty + 2;
                if (dinky_in_map(stack_mx, stack_my, s->map_w, s->map_h)) {
                    action = dinky_path_to(s, gscore, meta, stack_mx, stack_my, can_traverse, heap, touched);
                    if (action >= 0) return action;
                }
            }
            return d_dinky_cfg.act_noop;
        }

        if (rig == DINKY_RIG_NONE ||
            1 + visible_aligners + visible_scramblers + visible_miners < DINKY_SETUP_ORDER_LEN) {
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
                action = dinky_path_to(s, gscore, meta, kmx, kmy, can_traverse, heap, touched);
                if (action >= 0) return action;
                s->num_key_locs--;
            }

            int required_aligners = 0;
            int required_scramblers = 0;
            int required_miners = 0;
            int draft_rig_index = DINKY_SETUP_ORDER_LEN - 1;
            for (int i = 0; i < DINKY_SETUP_ORDER_LEN; i++) {
                int draft_rig = DINKY_SETUP_ORDER[i];
                if (draft_rig == DINKY_RIG_ALIGNER) required_aligners++;
                else if (draft_rig == DINKY_RIG_SCRAMBLER) required_scramblers++;
                else if (draft_rig == DINKY_RIG_MINER) required_miners++;

                if (visible_aligners < required_aligners ||
                    visible_scramblers < required_scramblers ||
                    visible_miners < required_miners) {
                    draft_rig_index = i;
                    break;
                }
            }

            s->preferred_rig = DINKY_SETUP_ORDER[draft_rig_index];
            bool need_to_wait = visible_aligners < required_aligners ||
                                visible_scramblers < required_scramblers ||
                                visible_miners < required_miners;
            if (need_to_wait) {
                int16_t station_tag = dinky_station_tag_for_rig(s->preferred_rig);
                if (dinky_get_nearby(s, station_tag, &tx, &ty)) {
                    action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                    if (action >= 0) return action;
                }
                return d_dinky_cfg.act_noop;
            }
        }
    }

    // -----------------------------------------------------------------------
    // Post-setup: if non-scrambler/non-aligner in enemy territory → flee
    // -----------------------------------------------------------------------
    if (rig != DINKY_RIG_SCRAMBLER && rig != DINKY_RIG_ALIGNER &&
        dinky_danger(s, pmx, pmy) == 2) {
        if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
            action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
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
            action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // If next to hub with cargo → deposit (bump into hub)
    // -----------------------------------------------------------------------
    if (dinky_next_to(s, d_dinky_cfg.tag_hub) && cargo > 0) {
        if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
            action = dinky_path_to_no_cache(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Aligner/Scrambler: take hearts from hub if available
    // -----------------------------------------------------------------------
    bool can_afford = dinky_can_afford_heart(sf);
    int heart_carry_limit = dinky_heart_carry_limit(s, rig);
    if ((rig == DINKY_RIG_ALIGNER || rig == DINKY_RIG_SCRAMBLER) &&
        dinky_next_to(s, d_dinky_cfg.tag_hub) &&
        sf->inv_heart < heart_carry_limit &&
        dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty) &&
        dinky_hearts_available(s, tx, ty, can_afford)) {
        action = dinky_path_to_no_cache(s, gscore, meta, tx, ty, can_traverse, heap, touched);
        if (action >= 0) {
            // Rotate ship target when aligner takes hearts
            if (rig == DINKY_RIG_ALIGNER) {
                s->ship_idx = (s->ship_idx + 1) % 4;
            }
            return action;
        }
    }

    action = dinky_follow_path_if_valid(s);
    if (action >= 0) return action;

    // -----------------------------------------------------------------------
    // Miner behavior
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_MINER) {
        int16_t ext_tag = dinky_lowest_resource_extractor(sf);

        if (cargo < DINKY_MINER_CARGO_MAX) {
            if (dinky_find_extractor(s, ext_tag, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
        }

        if (cargo == DINKY_MINER_CARGO_MAX) {
            if (dinky_find_friendly_dropoff(s, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
        }

        // Explore to find resources
        action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
        if (action >= 0) return action;

        // Fallback: any extractor
        bool found_any_extractor = dinky_find_any_extractor(s, &tx, &ty);
        if (found_any_extractor) {
            action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }

        // Miner exhausted map → switch to aligner or scrambler
        if (!found_any_extractor && s->step > 3000 && s->preferred_rig == DINKY_RIG_MINER) {
            if (dinky_rand_range(s, 0, 99) < 50) {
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
        if (heart_carry_limit > 0 &&
            sf->inv_heart == 0 &&
            dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty) &&
            dinky_hearts_available(s, tx, ty, can_afford)) {
            action = dinky_path_to_no_cache(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }

        if (sf->inv_heart > 0) {
            // Find enemy junction to scramble
            if (dinky_find_enemy_junction(s, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, true, heap, touched);
                if (action >= 0) return action;
            }

            // Head toward enemy spawn
            int16_t visible_ship_mx = s->ship_locs[s->ship_idx][0];
            int16_t visible_ship_my = s->ship_locs[s->ship_idx][1];
            int row_offset = visible_ship_mx - pmx;
            int col_offset = visible_ship_my - pmy;
            int row_radius = d_dinky_cfg.obs_half_h;
            int col_radius = d_dinky_cfg.obs_half_w;
            bool ship_visible =
                row_offset >= -row_radius && row_offset <= row_radius &&
                col_offset >= -col_radius && col_offset <= col_radius &&
                within_obs_shape(row_offset, col_offset, row_radius, col_radius);
            if (ship_visible) {
                s->ship_idx = (s->ship_idx + 1) % 4;
            }
            int16_t ship_mx = s->ship_locs[s->ship_idx][0];
            int16_t ship_my = s->ship_locs[s->ship_idx][1];
            if (dinky_in_map(ship_mx, ship_my, s->map_w, s->map_h)) {
                action = dinky_path_to(s, gscore, meta, ship_mx, ship_my, true, heap, touched);
                if (action >= 0) return action;
            }
        }

        // Explore aggressively (through danger)
        action = dinky_explore(s, gscore, meta, true, heap, touched, queue);
        if (action >= 0) return action;

        if (dinky_rand_range(s, 0, 99) < 50) {
            if (s->troubled_count > 0) {
                int16_t tmx = s->troubled[s->troubled_head][0];
                int16_t tmy = s->troubled[s->troubled_head][1];
                action = dinky_path_to(s, gscore, meta, tmx, tmy, true, heap, touched);
                if (action >= 0) {
                    int tail = (s->troubled_head + s->troubled_count) % DINKY_MAX_TROUBLED;
                    s->troubled[tail][0] = tmx;
                    s->troubled[tail][1] = tmy;
                    s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
                    return action;
                }
                s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
                s->troubled_count--;
            }
        } else if (dinky_get_random_junction(s, &tx, &ty)) {
            action = dinky_path_to(s, gscore, meta, tx, ty, true, heap, touched);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Aligner behavior
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_ALIGNER) {
        // Need hearts → go to hub
        if (heart_carry_limit > 0 &&
            sf->inv_heart == 0 &&
            dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty) &&
            dinky_hearts_available(s, tx, ty, can_afford)) {
            action = dinky_path_to_no_cache(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }

        if (sf->inv_heart > 0) {
            // Find neutral junction near other junctions
            if (dinky_find_junction_to_align(s, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
        }

        // Explore to find more junctions
        action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
        if (action >= 0) return action;

        if (dinky_rand_range(s, 0, 99) < 50) {
            if (s->troubled_count > 0) {
                int16_t tmx = s->troubled[s->troubled_head][0];
                int16_t tmy = s->troubled[s->troubled_head][1];
                action = dinky_path_to(s, gscore, meta, tmx, tmy, can_traverse, heap, touched);
                if (action >= 0) {
                    int tail = (s->troubled_head + s->troubled_count) % DINKY_MAX_TROUBLED;
                    s->troubled[tail][0] = tmx;
                    s->troubled[tail][1] = tmy;
                    s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
                    return action;
                }
                s->troubled_head = (s->troubled_head + 1) % DINKY_MAX_TROUBLED;
                s->troubled_count--;
            }
        } else if (dinky_get_random_junction(s, &tx, &ty)) {
            action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // No rig — emergency mining and rig acquisition
    // -----------------------------------------------------------------------
    if (rig == DINKY_RIG_NONE) {
        // Deposit cargo at friendly junction
        if (cargo == DINKY_CARGO_MAX) {
            if (dinky_find_friendly_junction(s, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
        }

        // Emergency mining when any resource is critically low
        if (sf->team_carbon < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_carbon_ext, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
            if (action >= 0) return action;
        }
        if (sf->team_oxygen < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_oxygen_ext, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
            if (action >= 0) return action;
        }
        if (sf->team_germanium < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_germanium_ext, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
            if (action >= 0) return action;
        }
        if (sf->team_silicon < DINKY_LOW_RESOURCES) {
            if (dinky_find_extractor(s, d_dinky_cfg.tag_silicon_ext, &tx, &ty)) {
                action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
                if (action >= 0) return action;
            }
            action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
            if (action >= 0) return action;
        }

        // Go get preferred rig
        int16_t station_tag = dinky_station_tag_for_rig(s->preferred_rig);
        if (dinky_get_nearby(s, station_tag, &tx, &ty)) {
            action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
            if (action >= 0) return action;
        }
    }

    // -----------------------------------------------------------------------
    // Fallback: explore
    // -----------------------------------------------------------------------
    action = dinky_explore(s, gscore, meta, can_traverse, heap, touched, queue);
    if (action >= 0) return action;

    // Last resort: go to hub
    if (dinky_get_nearby_friendly(s, d_dinky_cfg.tag_hub, &tx, &ty)) {
        action = dinky_path_to(s, gscore, meta, tx, ty, can_traverse, heap, touched);
        if (action >= 0) return action;
    }

    return d_dinky_cfg.act_noop;
}
