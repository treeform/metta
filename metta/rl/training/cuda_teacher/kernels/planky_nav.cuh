#pragma once

#include "planky_common.cuh"
#include "priority_queue.cuh"

// ---------------------------------------------------------------------------
// A* helpers using external dense arrays (state->astar_g, state->astar_from)
// astar_g[my * map_w + mx] = g-score (0x7FFF = unvisited)
// astar_from[(my * map_w + mx) * 2 + 0/1] = parent mx/my (-1 = start sentinel)
//
// Visited cells are tracked in thread-local arrays (visit_flat[], visit_n)
// so cleanup is O(visited_cells) rather than O(map_h*map_w).
// Local memory is coalesced by the CUDA compiler across threads in a warp,
// so O(visited) cleanup is much faster than a full map_h*map_w reset.
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Reconstruct path by following parent coord links in astar_from
// ---------------------------------------------------------------------------

__device__ int planky_reconstruct_path(
    const PlankyAgentState* state,
    int16_t goal_mx, int16_t goal_my,
    int16_t start_mx, int16_t start_my,
    int16_t path_out[][2], int max_path
) {
    const int MAX_TRACE = 512;
    int16_t trace[MAX_TRACE][2];
    int trace_len = 0;

    int16_t cur_mx = goal_mx, cur_my = goal_my;
    for (int steps = 0; steps < MAX_TRACE; steps++) {
        if (cur_mx == start_mx && cur_my == start_my) break;
        if (trace_len >= MAX_TRACE) break;
        trace[trace_len][0] = cur_mx;
        trace[trace_len][1] = cur_my;
        trace_len++;

        int idx = (int)cur_my * state->map_w + (int)cur_mx;
        int16_t par_mx = state->astar_from[idx * 2 + 0];
        int16_t par_my = state->astar_from[idx * 2 + 1];
        if (par_mx < 0) break;  // start node sentinel
        cur_mx = par_mx;
        cur_my = par_my;
    }

    // Reverse into path_out
    int out_len = 0;
    for (int i = trace_len - 1; i >= 0 && out_len < max_path; i--) {
        path_out[out_len][0] = trace[i][0];
        path_out[out_len][1] = trace[i][1];
        out_len++;
    }
    return out_len;
}

// ---------------------------------------------------------------------------
// A* with reachAdjacent mode
// Returns path length; fills state->cached_path
// ---------------------------------------------------------------------------

__device__ int planky_astar(
    PlankyAgentState* state,
    int16_t start_mx, int16_t start_my,
    int16_t target_mx, int16_t target_my,
    bool reach_adjacent,
    bool allow_unknown
) {
    if (!reach_adjacent && start_mx == target_mx && start_my == target_my) return 0;
    if (reach_adjacent && manhattan(start_mx, start_my, target_mx, target_my) == 1) return 0;

    // Neighbor order: N, S, E, W (matches Nim A* expansion order)
    constexpr int ASTAR_DX[4] = {0, 0, 1, -1};
    constexpr int ASTAR_DY[4] = {-1, 1, 0, 0};

    // Pre-compute goal set (matches Nim computeGoals)
    int16_t goals[5][2];
    int num_goals = 0;
    if (reach_adjacent) {
        for (int d = 0; d < 4; d++) {
            int gx = target_mx + ASTAR_DX[d];
            int gy = target_my + ASTAR_DY[d];
            if (in_map(gx, gy, state->map_w, state->map_h) && planky_is_traversable(state, gx, gy, true)) {
                goals[num_goals][0] = (int16_t)gx;
                goals[num_goals][1] = (int16_t)gy;
                num_goals++;
            }
        }
    } else {
        goals[0][0] = target_mx;
        goals[0][1] = target_my;
        num_goals = 1;
    }
    if (num_goals == 0) return 0;

    // Check if already at a goal
    for (int g = 0; g < num_goals; g++) {
        if (start_mx == goals[g][0] && start_my == goals[g][1]) return 0;
    }

    HeapEntry heap[ASTAR_MAX_OPEN];
    int heap_size = 0;

    // Local visited tracker for efficient cleanup — O(visited) resets instead of O(map_h*map_w).
    // int16_t saves 2 KB vs int per thread; flat index fits in int16 (map_h*map_w=16384 < 32767).
    // CUDA compiles local arrays as thread-local memory with coalesced warp access.
    int16_t visit_flat[ASTAR_MAX_OPEN];
    int visit_n = 0;

    // Heuristic: min manhattan to any goal (matches Nim)
    auto h = [&](int mx, int my) -> int16_t {
        int best = manhattan(mx, my, goals[0][0], goals[0][1]);
        for (int g = 1; g < num_goals; g++) {
            int d = manhattan(mx, my, goals[g][0], goals[g][1]);
            if (d < best) best = d;
        }
        return (int16_t)best;
    };

    // Push start node
    heap_push(heap, &heap_size, start_mx, start_my, h(start_mx, start_my));
    int start_flat = start_my * state->map_w + start_mx;
    state->astar_g[start_flat] = 0;
    state->astar_from[start_flat * 2 + 0] = -1;  // no parent (start sentinel)
    state->astar_from[start_flat * 2 + 1] = -1;
    if (visit_n < ASTAR_MAX_OPEN) visit_flat[visit_n++] = (int16_t)start_flat;

    int16_t found_mx = -1, found_my = -1;
    int iterations = 0;

    while (heap_size > 0) {
        if (iterations >= ASTAR_MAX_ITERATIONS) break;
        iterations++;

        HeapEntry cur = heap_pop(heap, &heap_size);
        int cur_flat = cur.my * state->map_w + cur.mx;
        int16_t cur_g = state->astar_g[cur_flat];

        // Check if we reached a goal (matches Nim's goalSet check)
        bool is_goal_cell = false;
        for (int g = 0; g < num_goals; g++) {
            if (cur.mx == goals[g][0] && cur.my == goals[g][1]) {
                is_goal_cell = true;
                break;
            }
        }
        if (is_goal_cell) {
            found_mx = cur.mx;
            found_my = cur.my;
            break;
        }

        for (int d = 0; d < 4; d++) {
            int nx = cur.mx + ASTAR_DX[d];
            int ny = cur.my + ASTAR_DY[d];
            if (!in_map(nx, ny, state->map_w, state->map_h)) continue;

            // Check if neighbor is a goal cell
            bool nb_is_goal = false;
            for (int g = 0; g < num_goals; g++) {
                if (nx == goals[g][0] && ny == goals[g][1]) {
                    nb_is_goal = true;
                    break;
                }
            }

            // Goal cells bypass traversability check (matches Nim)
            if (!nb_is_goal && !planky_is_traversable(state, nx, ny, allow_unknown)) continue;

            int16_t tent_g = cur_g + 1;
            int nb_flat = ny * state->map_w + nx;

            // Skip if already visited with equal or better g (O(1) lookup)
            if (state->astar_g[nb_flat] != (int16_t)0x7FFF && tent_g >= state->astar_g[nb_flat]) continue;

            // First visit: record for cleanup; skip if tracker full
            if (state->astar_g[nb_flat] == (int16_t)0x7FFF) {
                if (visit_n >= ASTAR_MAX_OPEN) continue;
                visit_flat[visit_n++] = (int16_t)nb_flat;
            }

            state->astar_g[nb_flat] = tent_g;
            state->astar_from[nb_flat * 2 + 0] = cur.mx;
            state->astar_from[nb_flat * 2 + 1] = cur.my;

            int16_t f = tent_g + h(nx, ny);
            heap_push(heap, &heap_size, (int16_t)nx, (int16_t)ny, f);
        }
    }

    // Reset only visited cells — O(visited_n) not O(map_h*map_w)
    for (int i = 0; i < visit_n; i++) state->astar_g[(int)visit_flat[i]] = (int16_t)0x7FFF;

    if (found_mx < 0) return 0;

    // Reconstruct path into cached_path following parent coord links
    int path_len = planky_reconstruct_path(
        state, found_mx, found_my, start_mx, start_my,
        state->cached_path, PLANKY_MAX_PATH
    );
    return path_len;
}

// ---------------------------------------------------------------------------
// Stuck detection (mirrors Nim Navigator.isStuck)
// ---------------------------------------------------------------------------

__device__ bool planky_is_stuck(const PlankyAgentState* s) {
    int hist_len = planky_nav_history_len(s);
    if (hist_len < 6) return false;

    // Check if last 6 positions have <= 2 unique values
    int16_t recent[6][2];
    for (int i = 0; i < 6; i++) {
        planky_nav_get_pos(s, hist_len - 6 + i, &recent[i][0], &recent[i][1]);
    }
    int unique = 0;
    int16_t seen[6][2];
    for (int i = 0; i < 6; i++) {
        bool found = false;
        for (int j = 0; j < unique; j++) {
            if (seen[j][0] == recent[i][0] && seen[j][1] == recent[i][1]) {
                found = true;
                break;
            }
        }
        if (!found) {
            seen[unique][0] = recent[i][0];
            seen[unique][1] = recent[i][1];
            unique++;
        }
    }
    if (unique <= 2) return true;

    // Check if current position appeared 2+ times in earlier history
    if (hist_len >= 20) {
        int16_t cur_x, cur_y;
        planky_nav_get_pos(s, hist_len - 1, &cur_x, &cur_y);
        int count = 0;
        int check_end = hist_len - 10;
        if (check_end < 0) check_end = 0;
        for (int i = 0; i < check_end; i++) {
            int16_t px, py;
            planky_nav_get_pos(s, i, &px, &py);
            if (px == cur_x && py == cur_y) count++;
        }
        if (count >= 2) return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// Random move
// ---------------------------------------------------------------------------

__device__ int planky_random_move(PlankyAgentState* s) {
    // Shuffle 4 directions
    int order[4] = {0, 1, 2, 3};
    for (int i = 3; i > 0; i--) {
        int j = rand_range(&s->rng, 0, i);
        int tmp = order[i]; order[i] = order[j]; order[j] = tmp;
    }

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    // Nim randomMove deltas: N, S, E, W
    constexpr int RAND_DX[4] = {0, 0, 1, -1};
    constexpr int RAND_DY[4] = {-1, 1, 0, 0};

    // Prefer explored, non-wall, non-structure cells (matches Nim)
    for (int i = 0; i < 4; i++) {
        int d = order[i];
        int nx = pmx + RAND_DX[d];
        int ny = pmy + RAND_DY[d];
        if (!in_map(nx, ny, s->map_w, s->map_h)) continue;
        if (planky_is_seen(s, nx, ny) &&
            s->map[ny * s->map_w + nx].tag != d_planky_cfg.tag_wall &&
            !planky_is_structure(s, nx, ny)) {
            return planky_delta_to_action(RAND_DX[d], RAND_DY[d]);
        }
    }
    // Fallback: any non-wall (matches Nim)
    for (int i = 0; i < 4; i++) {
        int d = order[i];
        int nx = pmx + RAND_DX[d];
        int ny = pmy + RAND_DY[d];
        if (!in_map(nx, ny, s->map_w, s->map_h)) continue;
        if (s->map[ny * s->map_w + nx].tag != d_planky_cfg.tag_wall) {
            return planky_delta_to_action(RAND_DX[d], RAND_DY[d]);
        }
    }
    return d_planky_cfg.act_noop;
}

// ---------------------------------------------------------------------------
// Break stuck: clear cache and history, take random move
// ---------------------------------------------------------------------------

__device__ int planky_break_stuck(PlankyAgentState* s) {
    planky_nav_clear_cache(s);
    s->pos_history_len = 0;
    s->pos_history_start = 0;
    return planky_random_move(s);
}

// ---------------------------------------------------------------------------
// Greedy move toward target
// ---------------------------------------------------------------------------

__device__ int planky_move_toward_greedy(PlankyAgentState* s, int16_t tgt_mx, int16_t tgt_my) {
    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);
    int dr = tgt_my - pmy;
    int dc = tgt_mx - pmx;

    int primary_dx, primary_dy, secondary_dx, secondary_dy;
    int adr = (dr < 0) ? -dr : dr;
    int adc = (dc < 0) ? -dc : dc;

    // Matches Nim: `if dc > 0: ... else: ...` — when dc/dr == 0, Nim takes else branch
    if (adr >= adc) {
        primary_dx = 0; primary_dy = (dr > 0) ? 1 : -1;
        secondary_dx = (dc > 0) ? 1 : -1;
        secondary_dy = 0;
    } else {
        primary_dx = (dc > 0) ? 1 : -1; primary_dy = 0;
        secondary_dx = 0;
        secondary_dy = (dr > 0) ? 1 : -1;
    }

    // Try primary
    int nx = pmx + primary_dx;
    int ny = pmy + primary_dy;
    if (in_map(nx, ny, s->map_w, s->map_h) && s->map[ny * s->map_w + nx].tag != d_planky_cfg.tag_wall &&
        !planky_is_structure(s, nx, ny) && !planky_has_agent(s, nx, ny)) {
        return planky_delta_to_action(primary_dx, primary_dy);
    }
    // Try secondary
    nx = pmx + secondary_dx;
    ny = pmy + secondary_dy;
    if (in_map(nx, ny, s->map_w, s->map_h) && s->map[ny * s->map_w + nx].tag != d_planky_cfg.tag_wall &&
        !planky_is_structure(s, nx, ny) && !planky_has_agent(s, nx, ny)) {
        return planky_delta_to_action(secondary_dx, secondary_dy);
    }
    return planky_random_move(s);
}

// ---------------------------------------------------------------------------
// getAction: main navigation entry point
// Returns action to move toward target, with caching and stuck detection
// ---------------------------------------------------------------------------

__device__ int planky_get_action(
    PlankyAgentState* s,
    int16_t target_mx, int16_t target_my,
    bool reach_adjacent
) {
    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    // Add current position to history
    planky_nav_add_pos(s, (int16_t)pmx, (int16_t)pmy);

    // Stuck detection
    if (planky_is_stuck(s)) {
        return planky_break_stuck(s);
    }

    // Already at target
    if (!reach_adjacent && pmx == target_mx && pmy == target_my) {
        return d_planky_cfg.act_noop;
    }
    if (reach_adjacent && manhattan(pmx, pmy, target_mx, target_my) == 1) {
        return d_planky_cfg.act_noop;
    }

    // Check cached path
    int path_len = 0;
    bool cache_valid = false;

    if (s->has_cached_target &&
        s->cached_target_mx == target_mx && s->cached_target_my == target_my &&
        s->cached_reach_adjacent == (reach_adjacent ? 1 : 0) &&
        s->cached_path_len > 0) {
        // Validate: agent must be where we expected (i.e. it followed our suggestion)
        bool ok = (pmx == s->expected_pos_mx && pmy == s->expected_pos_my);
        // Also check no agents blocking the path
        for (int i = 0; ok && i < s->cached_path_len; i++) {
            if (planky_has_agent(s, s->cached_path[i][0], s->cached_path[i][1])) {
                ok = false;
            }
        }
        if (ok) {
            path_len = s->cached_path_len;
            cache_valid = true;
        }
    }

    if (!cache_valid) {
        // Try A* without allowing unknown cells first
        path_len = planky_astar(s, (int16_t)pmx, (int16_t)pmy,
                                target_mx, target_my, reach_adjacent, false);
        if (path_len == 0) {
            // Retry allowing unknown cells
            path_len = planky_astar(s, (int16_t)pmx, (int16_t)pmy,
                                    target_mx, target_my, reach_adjacent, true);
        }
        s->cached_path_len = (int8_t)path_len;
        s->cached_target_mx = target_mx;
        s->cached_target_my = target_my;
        s->cached_reach_adjacent = reach_adjacent ? 1 : 0;
        s->has_cached_target = 1;
    }

    if (path_len == 0) {
        return planky_move_toward_greedy(s, target_mx, target_my);
    }

    int16_t next_mx = s->cached_path[0][0];
    int16_t next_my = s->cached_path[0][1];

    // Agent blocking next cell — try sidestep
    // Nim sidestep order: N, S, W, E
    if (planky_has_agent(s, next_mx, next_my)) {
        constexpr int SIDE_DX[4] = {0, 0, -1, 1};
        constexpr int SIDE_DY[4] = {-1, 1, 0, 0};
        int current_dist = manhattan(pmx, pmy, target_mx, target_my);
        int16_t best_mx = -1, best_my = -1;
        int best_score = 9999;
        for (int d = 0; d < 4; d++) {
            int sx = pmx + SIDE_DX[d];
            int sy = pmy + SIDE_DY[d];
            if (sx == next_mx && sy == next_my) continue;
            if (!planky_is_traversable(s, sx, sy, true)) continue;
            int new_dist = manhattan(sx, sy, target_mx, target_my);
            int score = new_dist - current_dist;
            if (score < best_score) {
                best_score = score;
                best_mx = sx; best_my = sy;
            }
        }
        if (best_mx >= 0 && best_score <= 2) {
            planky_nav_clear_cache(s);
            return planky_delta_to_action(best_mx - pmx, best_my - pmy);
        }
        return d_planky_cfg.act_noop;
    }

    // Record where agent should be if it follows this suggestion
    s->expected_pos_mx = next_mx;
    s->expected_pos_my = next_my;

    // Advance cached path
    if (path_len > 1) {
        for (int i = 0; i < path_len - 1; i++) {
            s->cached_path[i][0] = s->cached_path[i + 1][0];
            s->cached_path[i][1] = s->cached_path[i + 1][1];
        }
        s->cached_path_len--;
    } else {
        s->cached_path_len = 0;
    }

    return planky_delta_to_action(next_mx - pmx, next_my - pmy);
}

// ---------------------------------------------------------------------------
// Direction-biased BFS frontier exploration
// ---------------------------------------------------------------------------

// Direction bias: 0=north, 1=east, 2=south, 3=west
__device__ int planky_direction_bias(int agent_id) {
    return agent_id % 4;
}

// Ordered deltas for direction bias
// north: N,W,E,S; east: E,N,S,W; south: S,W,E,N; west: W,N,S,E
__device__ void planky_ordered_deltas(int bias, int dx_out[4], int dy_out[4]) {
    switch (bias) {
        case 0: // north
            dx_out[0]=0; dy_out[0]=-1; dx_out[1]=-1; dy_out[1]=0;
            dx_out[2]=1; dy_out[2]=0;  dx_out[3]=0;  dy_out[3]=1;
            break;
        case 1: // east
            dx_out[0]=1; dy_out[0]=0;  dx_out[1]=0;  dy_out[1]=-1;
            dx_out[2]=0; dy_out[2]=1;  dx_out[3]=-1; dy_out[3]=0;
            break;
        case 2: // south
            dx_out[0]=0; dy_out[0]=1;  dx_out[1]=-1; dy_out[1]=0;
            dx_out[2]=1; dy_out[2]=0;  dx_out[3]=0;  dy_out[3]=-1;
            break;
        case 3: // west
            dx_out[0]=-1; dy_out[0]=0; dx_out[1]=0;  dy_out[1]=-1;
            dx_out[2]=0;  dy_out[2]=1; dx_out[3]=1;  dy_out[3]=0;
            break;
        default:
            dx_out[0]=0; dy_out[0]=-1; dx_out[1]=0;  dy_out[1]=1;
            dx_out[2]=-1;dy_out[2]=0;  dx_out[3]=1;  dy_out[3]=0;
            break;
    }
}

// Find nearest unexplored frontier cell using BFS
__device__ bool planky_find_frontier(
    PlankyAgentState* s,
    int bias,
    int16_t* out_mx, int16_t* out_my
) {
    // BFS queue (stored as map coords)
    int16_t queue[BFS_MAX_STACK][2];
    int16_t qdist[BFS_MAX_STACK];
    int q_head = 0, q_tail = 0;

    // Track BFS visited (bit 3)
    int16_t touched[BFS_MAX_STACK][2];
    int num_touched = 0;

    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    queue[q_tail][0] = (int16_t)pmx;
    queue[q_tail][1] = (int16_t)pmy;
    qdist[q_tail] = 0;
    q_tail++;

    s->map[pmy * s->map_w + pmx].flags |= 8;
    touched[num_touched][0] = (int16_t)pmx;
    touched[num_touched][1] = (int16_t)pmy;
    num_touched++;

    int dx[4], dy[4];
    planky_ordered_deltas(bias, dx, dy);

    bool found = false;

    while (q_head < q_tail) {
        int16_t cx = queue[q_head][0];
        int16_t cy = queue[q_head][1];
        int16_t dist = qdist[q_head];
        q_head++;

        if (dist > 50) continue;

        for (int d = 0; d < 4; d++) {
            int nx = cx + dx[d];
            int ny = cy + dy[d];
            if (!in_map(nx, ny, s->map_w, s->map_h)) continue;
            if (s->map[ny * s->map_w + nx].flags & 8) continue;

            // Mark visited
            if (num_touched >= BFS_MAX_STACK) continue;
            s->map[ny * s->map_w + nx].flags |= 8;
            touched[num_touched][0] = (int16_t)nx;
            touched[num_touched][1] = (int16_t)ny;
            num_touched++;

            if (!planky_is_seen(s, nx, ny)) {
                // Check if any neighbor is explored and free
                for (int d2 = 0; d2 < 4; d2++) {
                    int ax = nx + dx[d2];
                    int ay = ny + dy[d2];
                    if (!in_map(ax, ay, s->map_w, s->map_h)) continue;
                    if (planky_is_seen(s, ax, ay)) {
                        const CellCompact* ac = &s->map[ay * s->map_w + ax];
                        // Nim isFree: explored AND no entity at all
                        if ((ac->flags & 1) && ac->tag == -1 && !(ac->flags & 2)) {
                            *out_mx = (int16_t)nx;
                            *out_my = (int16_t)ny;
                            found = true;
                            goto cleanup;
                        }
                    }
                }
                continue;
            }

            if (planky_is_traversable(s, nx, ny, false)) {
                if (q_tail < BFS_MAX_STACK) {
                    queue[q_tail][0] = (int16_t)nx;
                    queue[q_tail][1] = (int16_t)ny;
                    qdist[q_tail] = dist + 1;
                    q_tail++;
                }
            }
        }
    }

cleanup:
    // Clear BFS marks
    for (int i = 0; i < num_touched; i++) {
        s->map[touched[i][1] * s->map_w + touched[i][0]].flags &= ~8;
    }
    return found;
}

// ---------------------------------------------------------------------------
// Explore: find frontier and navigate to it
// ---------------------------------------------------------------------------

__device__ int planky_explore(PlankyAgentState* s, int agent_id) {
    int pmx = to_mx(s->pos_x, s->map_w);
    int pmy = to_my(s->pos_y, s->map_h);

    // Add to history (matches Nim explore which also adds to history)
    planky_nav_add_pos(s, (int16_t)pmx, (int16_t)pmy);

    // Stuck detection (matches Nim explore)
    if (planky_is_stuck(s)) {
        return planky_break_stuck(s);
    }

    int bias = planky_direction_bias(agent_id);
    int16_t front_mx, front_my;
    if (planky_find_frontier(s, bias, &front_mx, &front_my)) {
        return planky_get_action(s, front_mx, front_my, false);
    }

    return planky_random_move(s);
}
