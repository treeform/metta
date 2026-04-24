#include <torch/extension.h>
#include <cuda_runtime.h>
#include <cstring>

#include "kernels/planky_goals.cuh"

// ---------------------------------------------------------------------------
// Main kernel: one thread per agent
// ---------------------------------------------------------------------------

__global__ void planky_step_kernel(
    const uint8_t* __restrict__ obs,      // [N, T, 3] flattened
    int64_t* __restrict__ actions,         // [N]
    PlankyAgentState* __restrict__ states, // [N]
    const bool* __restrict__ dones,        // [N] or nullptr
    int N, int T,
    int map_w, int map_h,
    int16_t* __restrict__ global_astar_g,    // [N * map_h * map_w]
    int16_t* __restrict__ global_astar_from, // [N * map_h * map_w * 2]
    CellCompact* __restrict__ global_map,    // [N * map_h * map_w]
    uint32_t* __restrict__ global_seen       // [N * ((map_h * map_w + 31) / 32)]
) {
    int agent_id = blockIdx.x * blockDim.x + threadIdx.x;
    if (agent_id >= N) return;

    PlankyAgentState* state = &states[agent_id];

    // Set per-agent A* pointers into external tensors
    state->astar_g    = &global_astar_g[agent_id * map_h * map_w];
    state->astar_from = &global_astar_from[agent_id * map_h * map_w * 2];
    // Set per-agent map/seen pointers into external tensors
    int seen_stride = (map_h * map_w + 31) / 32;
    state->map  = &global_map[agent_id * map_h * map_w];
    state->seen = &global_seen[agent_id * seen_stride];
    state->map_w = map_w;
    state->map_h = map_h;

    // -----------------------------------------------------------------------
    // Episode reset
    // -----------------------------------------------------------------------
    if (agent_done(dones, agent_id)) {
        state->first_step = 1;
        state->pos_x = 0;
        state->pos_y = 0;
        state->num_specials = 0;
        state->step_in_episode = -1;  // First increment brings to 0 (matches Nim)

        // Clear map
        for (int y = 0; y < map_h; y++)
            for (int x = 0; x < map_w; x++) {
                state->map[y * map_w + x].tag = -1;
                state->map[y * map_w + x].flags = 0;
            }
        // Clear seen bitfield
        for (int j = 0; j < seen_stride; j++)
            state->seen[j] = 0;

        // Reset blackboard
        PlankyBlackboard* bb = &state->bb;
        *bb = {};
        bb->target_resource = -1;
        bb->bottleneck_target = -1;
        bb->change_role = -1;
        bb->hub_corner_idx = -1;
        bb->emg_last_cargo = -1;
        bb->fb_last_cargo = -1;
        bb->gear_giveup_step = -9999;
        bb->heart_cooldown_until = 0;
        bb->align_hub_scan_idx = -1;
        bb->align_target_mx = -1;
        bb->align_target_my = -1;

        // Reset role from constant memory
        state->assigned_role = d_agent_roles[agent_id < kMaxPlankyAgentRoles ? agent_id : 0];
        state->effective_role = state->assigned_role;

        // Convert-to-scrambler step
        state->convert_scrambler_step = (agent_id == d_convert_scrambler_id) ? 1000 : -1;

        // Reset navigator
        state->pos_history_len = 0;
        state->pos_history_start = 0;
        planky_nav_clear_cache(state);
    }

    const uint8_t* my_obs = &obs[agent_id * T * 3];

    // -----------------------------------------------------------------------
    // Step 1: Quick scan for self/position features
    // -----------------------------------------------------------------------
    PlankySelfFeatures sf;
    planky_init_self_features(&sf);

    int halfW = d_planky_cfg.obs_half_w;
    int halfH = d_planky_cfg.obs_half_h;

    for (int t = 0; t < T; t++) {
        uint8_t loc_packed = my_obs[t * 3];
        uint8_t feat_id    = my_obs[t * 3 + 1];
        uint8_t val        = my_obs[t * 3 + 2];
        if (loc_packed == 0xFF && feat_id == 0xFF && val == 0xFF) break;

        bool is_self = false;
        if (loc_packed == 0xFE) {
            is_self = true;
        } else if (loc_packed != 0xFF) {
            int ry = (int)(loc_packed >> 4) - halfH;
            int rx = (int)(loc_packed & 0x0F) - halfW;
            if (rx == 0 && ry == 0) is_self = true;
        }
        if (is_self) {
            planky_parse_self_feature(&sf, feat_id, val);
        }
    }

    // Step 2: Update position
    planky_update_position(state, &sf);

    // Step 3: Full observation parse (writes map + self features)
    planky_parse_observations(my_obs, T, state, &sf);

    // Step 4: Clear stale visible cells
    planky_clear_visible_stale(state);

    // Step 5: Increment step counter
    state->step_in_episode++;

    // -----------------------------------------------------------------------
    // Death/respawn detection (matches nlanky: position jump >20 → reset)
    // -----------------------------------------------------------------------
    PlankyBlackboard* bb = &state->bb;
    int pmx = to_mx(state->pos_x, map_w);
    int pmy = to_my(state->pos_y, map_h);

    if (bb->has_last_pos) {
        int respawn_dist = manhattan(state->pos_x, state->pos_y,
                                     bb->last_pos_x, bb->last_pos_y);
        if (respawn_dist > 20) {
            // Clear navigator
            planky_nav_clear_cache(state);
            state->pos_history_len = 0;
            state->pos_history_start = 0;
            // Reset blackboard state
            bb->depositing = 0;
            bb->at_extractor = 0;
            bb->emergency_mine_active = 0;
            bb->move_fail_count = 0;
            bb->heart_hub_bumps = 0;
            bb->target_resource = -1;
            // Clear far entities (>30 cells from new position)
            for (int i = state->num_specials - 1; i >= 0; i--) {
                int dist = manhattan(to_wx(state->specials[i].mx, map_w),
                                     to_wy(state->specials[i].my, map_h),
                                     state->pos_x, state->pos_y);
                if (dist > 30) {
                    state->specials[i] = state->specials[state->num_specials - 1];
                    state->num_specials--;
                }
            }
            // Clear far map cells and seen bits (matches Nim clearFarEntities)
            for (int my = 0; my < map_h; my++) {
                for (int mx = 0; mx < map_w; mx++) {
                    int dist = manhattan(to_wx(mx, map_w), to_wy(my, map_h),
                                         state->pos_x, state->pos_y);
                    if (dist > 30) {
                        state->map[my * map_w + mx].tag = -1;
                        state->map[my * map_w + mx].flags = 0;
                        clear_seen_bit(state->seen, mx, my, map_w);
                    }
                }
            }
        }
    }

    if (bb->has_last_pos && bb->last_was_move &&
        pmx == to_mx(bb->last_pos_x, map_w) && pmy == to_my(bb->last_pos_y, map_h)) {
        bb->move_fail_count++;
        if (bb->move_fail_count >= 3) {
            planky_nav_clear_cache(state);
        }
        if (bb->move_fail_count >= 6) {
            bb->target_resource = -1;
            bb->move_fail_count = 0;
        }
    } else {
        bb->move_fail_count = 0;
    }
    bb->last_pos_x = state->pos_x;
    bb->last_pos_y = state->pos_y;
    bb->has_last_pos = 1;

    // -----------------------------------------------------------------------
    // Role switching
    // -----------------------------------------------------------------------

    // Time-based: first aligner → scrambler at step 1000
    if (state->convert_scrambler_step >= 0 &&
        state->step_in_episode == state->convert_scrambler_step) {
        state->assigned_role = ROLE_SCRAMBLER;
        bb->change_role = ROLE_SCRAMBLER;
    }

    // Miner → aligner when team well-stocked
    int vibe = sf.current_vibe;
    int vibe_role = planky_vibe_to_role(vibe);
    if (vibe_role == ROLE_MINER && planky_cargo_total(&sf) == 0) {
        if (sf.team_carbon > 100 && sf.team_oxygen > 100 &&
            sf.team_germanium > 100 && sf.team_silicon > 100) {
            bb->change_role = ROLE_ALIGNER;
        }
    }

    // Aligner → miner when can't afford gear or hearts
    if (vibe_role == ROLE_ALIGNER && sf.inv_aligner_gear <= 0 && sf.inv_heart <= 0) {
        bool can_afford_gear = sf.team_carbon >= 4 && sf.team_oxygen >= 2 &&
                               sf.team_germanium >= 2 && sf.team_silicon >= 2;
        bool can_afford_hearts = sf.team_carbon >= 8 && sf.team_oxygen >= 8 &&
                                 sf.team_germanium >= 8 && sf.team_silicon >= 8;
        if (!can_afford_gear && !can_afford_hearts) {
            bb->change_role = ROLE_MINER;
        }
    }

    // Apply role change
    if (bb->change_role >= 0) {
        int new_role = bb->change_role;
        bb->change_role = -1;
        int action = planky_vibe_action_for_role(new_role);
        bb->last_was_move = 0;
        actions[agent_id] = (int64_t)action;
        return;
    }

    // Map vibe → effective role
    int effective_role;
    if (vibe == d_planky_cfg.vibe_default) {
        // Default vibe → set assigned role vibe
        int assigned = state->assigned_role;
        if (assigned == ROLE_MINER || assigned == ROLE_SCOUT ||
            assigned == ROLE_ALIGNER || assigned == ROLE_SCRAMBLER) {
            int action = planky_vibe_action_for_role(assigned);
            bb->last_was_move = 0;
            actions[agent_id] = (int64_t)action;
            return;
        }
        effective_role = ROLE_STEM;
    } else if (vibe == d_planky_cfg.vibe_gear) {
        // Gear vibe → stem role (Nim does NOT immediately change vibe here;
        // stem's SelectRole goal handles it on the next step)
        effective_role = ROLE_STEM;
    } else if (vibe_role >= 0) {
        effective_role = vibe_role;
    } else {
        // Unknown vibe → set assigned role
        int assigned = state->assigned_role;
        if (assigned == ROLE_MINER || assigned == ROLE_SCOUT ||
            assigned == ROLE_ALIGNER || assigned == ROLE_SCRAMBLER) {
            int action = planky_vibe_action_for_role(assigned);
            bb->last_was_move = 0;
            actions[agent_id] = (int64_t)action;
            return;
        }
        effective_role = ROLE_STEM;
    }

    state->effective_role = (int8_t)effective_role;

    // -----------------------------------------------------------------------
    // Force explore on excessive move failures
    // -----------------------------------------------------------------------
    int action;
    if (bb->move_fail_count >= 6) {
        action = planky_explore(state, agent_id);
    } else {
        // Goal evaluation
        action = planky_evaluate_goals(state, &sf, agent_id);
    }

    // Track whether this action is a move
    bb->last_was_move = (action == d_planky_cfg.act_move_north ||
                         action == d_planky_cfg.act_move_south ||
                         action == d_planky_cfg.act_move_west ||
                         action == d_planky_cfg.act_move_east) ? 1 : 0;

    actions[agent_id] = (int64_t)action;
}

// ---------------------------------------------------------------------------
// Host-side functions
// ---------------------------------------------------------------------------

void planky_set_config(
    // Action IDs
    int act_noop,
    int act_move_north, int act_move_south, int act_move_west, int act_move_east,
    int act_vibe_miner, int act_vibe_scout, int act_vibe_aligner, int act_vibe_scrambler,
    // Feature IDs — self
    int feat_tag, int feat_group, int feat_vibe, int feat_last_action,
    int feat_inv_energy, int feat_inv_hp,
    int feat_inv_carbon, int feat_inv_oxygen, int feat_inv_germanium, int feat_inv_silicon,
    int feat_inv_heart, int feat_inv_influence,
    int feat_inv_miner, int feat_inv_scout, int feat_inv_aligner, int feat_inv_scrambler,
    // Power features
    int feat_inv_carbon_p1, int feat_inv_carbon_p2,
    int feat_inv_oxygen_p1, int feat_inv_oxygen_p2,
    int feat_inv_germanium_p1, int feat_inv_germanium_p2,
    int feat_inv_silicon_p1, int feat_inv_silicon_p2,
    int feat_inv_heart_p1, int feat_inv_heart_p2,
    int feat_inv_hp_p1, int feat_inv_hp_p2,
    // Team inventory
    int feat_team_carbon, int feat_team_oxygen,
    int feat_team_germanium, int feat_team_silicon,
    int feat_team_heart, int feat_team_influence,
    int feat_team_carbon_p1, int feat_team_carbon_p2,
    int feat_team_oxygen_p1, int feat_team_oxygen_p2,
    int feat_team_germanium_p1, int feat_team_germanium_p2,
    int feat_team_silicon_p1, int feat_team_silicon_p2,
    int feat_team_heart_p1, int feat_team_heart_p2,
    int feat_team_influence_p1, int feat_team_influence_p2,
    // Entity
    int feat_remaining_uses,
    int feat_territory_here, int feat_territory_north, int feat_territory_south,
    int feat_territory_west, int feat_territory_east,
    int feat_clipped,
    // Position
    int feat_lp_east, int feat_lp_west, int feat_lp_north, int feat_lp_south,
    // Tags
    int tag_agent, int tag_wall, int tag_hub, int tag_chest, int tag_junction,
    int tag_carbon_ext, int tag_oxygen_ext, int tag_germanium_ext, int tag_silicon_ext,
    int tag_miner, int tag_scout, int tag_aligner, int tag_scrambler,
    int tag_team_cogs, int tag_team_clips,
    // Vibes
    int vibe_miner, int vibe_scout, int vibe_aligner, int vibe_scrambler,
    int vibe_default, int vibe_gear,
    // Obs dims
    int obs_half_w, int obs_half_h, int num_tokens, int token_dim,
    int inventory_token_base
) {
    PlankyEnvConfig cfg = {};

    cfg.act_noop = act_noop;
    cfg.act_move_north = act_move_north; cfg.act_move_south = act_move_south;
    cfg.act_move_west = act_move_west; cfg.act_move_east = act_move_east;
    cfg.act_vibe_miner = act_vibe_miner; cfg.act_vibe_scout = act_vibe_scout;
    cfg.act_vibe_aligner = act_vibe_aligner; cfg.act_vibe_scrambler = act_vibe_scrambler;

    cfg.feat_tag = feat_tag; cfg.feat_group = feat_group;
    cfg.feat_vibe = feat_vibe; cfg.feat_last_action = feat_last_action;
    cfg.feat_inv_energy = feat_inv_energy; cfg.feat_inv_hp = feat_inv_hp;
    cfg.feat_inv_carbon = feat_inv_carbon; cfg.feat_inv_oxygen = feat_inv_oxygen;
    cfg.feat_inv_germanium = feat_inv_germanium; cfg.feat_inv_silicon = feat_inv_silicon;
    cfg.feat_inv_heart = feat_inv_heart; cfg.feat_inv_influence = feat_inv_influence;
    cfg.feat_inv_miner = feat_inv_miner; cfg.feat_inv_scout = feat_inv_scout;
    cfg.feat_inv_aligner = feat_inv_aligner; cfg.feat_inv_scrambler = feat_inv_scrambler;
    cfg.feat_inv_carbon_p1 = feat_inv_carbon_p1; cfg.feat_inv_carbon_p2 = feat_inv_carbon_p2;
    cfg.feat_inv_oxygen_p1 = feat_inv_oxygen_p1; cfg.feat_inv_oxygen_p2 = feat_inv_oxygen_p2;
    cfg.feat_inv_germanium_p1 = feat_inv_germanium_p1; cfg.feat_inv_germanium_p2 = feat_inv_germanium_p2;
    cfg.feat_inv_silicon_p1 = feat_inv_silicon_p1; cfg.feat_inv_silicon_p2 = feat_inv_silicon_p2;
    cfg.feat_inv_heart_p1 = feat_inv_heart_p1; cfg.feat_inv_heart_p2 = feat_inv_heart_p2;
    cfg.feat_inv_hp_p1 = feat_inv_hp_p1; cfg.feat_inv_hp_p2 = feat_inv_hp_p2;
    cfg.feat_team_carbon = feat_team_carbon;
    cfg.feat_team_oxygen = feat_team_oxygen;
    cfg.feat_team_germanium = feat_team_germanium;
    cfg.feat_team_silicon = feat_team_silicon;
    cfg.feat_team_heart = feat_team_heart;
    cfg.feat_team_influence = feat_team_influence;
    cfg.feat_team_carbon_p1 = feat_team_carbon_p1;
    cfg.feat_team_carbon_p2 = feat_team_carbon_p2;
    cfg.feat_team_oxygen_p1 = feat_team_oxygen_p1;
    cfg.feat_team_oxygen_p2 = feat_team_oxygen_p2;
    cfg.feat_team_germanium_p1 = feat_team_germanium_p1;
    cfg.feat_team_germanium_p2 = feat_team_germanium_p2;
    cfg.feat_team_silicon_p1 = feat_team_silicon_p1;
    cfg.feat_team_silicon_p2 = feat_team_silicon_p2;
    cfg.feat_team_heart_p1 = feat_team_heart_p1;
    cfg.feat_team_heart_p2 = feat_team_heart_p2;
    cfg.feat_team_influence_p1 = feat_team_influence_p1;
    cfg.feat_team_influence_p2 = feat_team_influence_p2;
    cfg.feat_remaining_uses = feat_remaining_uses;
    cfg.feat_territory_here = feat_territory_here;
    cfg.feat_territory_north = feat_territory_north;
    cfg.feat_territory_south = feat_territory_south;
    cfg.feat_territory_west = feat_territory_west;
    cfg.feat_territory_east = feat_territory_east;
    cfg.feat_clipped = feat_clipped;
    cfg.feat_lp_east = feat_lp_east; cfg.feat_lp_west = feat_lp_west;
    cfg.feat_lp_north = feat_lp_north; cfg.feat_lp_south = feat_lp_south;

    cfg.tag_agent = tag_agent; cfg.tag_wall = tag_wall;
    cfg.tag_hub = tag_hub; cfg.tag_chest = tag_chest; cfg.tag_junction = tag_junction;
    cfg.tag_carbon_ext = tag_carbon_ext; cfg.tag_oxygen_ext = tag_oxygen_ext;
    cfg.tag_germanium_ext = tag_germanium_ext; cfg.tag_silicon_ext = tag_silicon_ext;
    cfg.tag_miner = tag_miner; cfg.tag_scout = tag_scout;
    cfg.tag_aligner = tag_aligner; cfg.tag_scrambler = tag_scrambler;
    cfg.tag_team_cogs = tag_team_cogs; cfg.tag_team_clips = tag_team_clips;

    cfg.vibe_miner = vibe_miner; cfg.vibe_scout = vibe_scout;
    cfg.vibe_aligner = vibe_aligner; cfg.vibe_scrambler = vibe_scrambler;
    cfg.vibe_default = vibe_default; cfg.vibe_gear = vibe_gear;

    cfg.obs_half_w = obs_half_w; cfg.obs_half_h = obs_half_h;
    cfg.num_tokens = num_tokens; cfg.token_dim = token_dim;
    cfg.inventory_token_base = inventory_token_base;

    cudaMemcpyToSymbol(d_planky_cfg, &cfg, sizeof(PlankyEnvConfig));
}

void planky_set_roles(
    torch::Tensor roles_tensor,  // [N] int8 on CPU
    int convert_scrambler_id
) {
    TORCH_CHECK(roles_tensor.dtype() == torch::kInt8, "roles must be int8");
    int N = roles_tensor.size(0);
    TORCH_CHECK(
        N <= kMaxPlankyAgentRoles,
        "planky_set_roles: N=",
        N,
        " exceeds max ",
        kMaxPlankyAgentRoles,
        " agents; increase d_agent_roles array size"
    );
    int8_t roles_buf[kMaxPlankyAgentRoles] = {};
    memcpy(roles_buf, roles_tensor.data_ptr<int8_t>(), N * sizeof(int8_t));
    cudaMemcpyToSymbol(d_agent_roles, roles_buf, kMaxPlankyAgentRoles * sizeof(int8_t));
    cudaMemcpyToSymbol(d_convert_scrambler_id, &convert_scrambler_id, sizeof(int));
}

// Agent state initialization kernel
__global__ void planky_init_states_kernel(
    PlankyAgentState* states, int N,
    int map_w, int map_h,
    CellCompact* global_map,
    uint32_t* global_seen
) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    PlankyAgentState* s = &states[i];

    s->first_step = 1;
    s->pos_x = 0; s->pos_y = 0;
    s->num_specials = 0;
    s->step_in_episode = -1;  // First increment brings to 0 (matches Nim)
    s->rng = nim_init_rand((int64_t)i);  // Nim seeds with agent_id directly

    // Set runtime map dimensions and external buffer pointers
    s->map_w = map_w;
    s->map_h = map_h;
    int seen_stride = (map_h * map_w + 31) / 32;
    s->map  = &global_map[i * map_h * map_w];
    s->seen = &global_seen[i * seen_stride];

    // Clear map
    for (int y = 0; y < map_h; y++)
        for (int x = 0; x < map_w; x++) {
            s->map[y * map_w + x].tag = -1;
            s->map[y * map_w + x].flags = 0;
        }
    for (int j = 0; j < seen_stride; j++)
        s->seen[j] = 0;

    // Init blackboard
    PlankyBlackboard* bb = &s->bb;
    *bb = {};
    bb->target_resource = -1;
    bb->bottleneck_target = -1;
    bb->change_role = -1;
    bb->hub_corner_idx = -1;
    bb->emg_last_cargo = -1;
    bb->fb_last_cargo = -1;
    bb->gear_giveup_step = -9999;
    bb->align_hub_scan_idx = -1;
    bb->align_target_mx = -1;
    bb->align_target_my = -1;

    // Set role from constant memory
    s->assigned_role = d_agent_roles[i < kMaxPlankyAgentRoles ? i : 0];
    s->effective_role = s->assigned_role;
    s->convert_scrambler_step = (i == d_convert_scrambler_id) ? 1000 : -1;

    // Navigator
    s->pos_history_len = 0;
    s->pos_history_start = 0;
    planky_nav_clear_cache(s);

    // Zero special cells
    for (int j = 0; j < PLANKY_MAX_SPECIAL_CELLS; j++)
        s->specials[j] = {};
}

torch::Tensor planky_init_states_impl(
    int num_agents, torch::Device device,
    int map_w, int map_h,
    torch::Tensor global_map,
    torch::Tensor global_seen
) {
    TORCH_CHECK(global_map.is_cuda(), "global_map must be on CUDA");
    TORCH_CHECK(global_seen.is_cuda(), "global_seen must be on CUDA");

    int64_t bytes = (int64_t)num_agents * sizeof(PlankyAgentState);
    auto options = torch::TensorOptions().dtype(torch::kUInt8).device(device);
    auto states = torch::empty({bytes}, options);

    PlankyAgentState* ptr = reinterpret_cast<PlankyAgentState*>(states.data_ptr<uint8_t>());
    CellCompact* map_ptr = reinterpret_cast<CellCompact*>(global_map.data_ptr<uint8_t>());
    uint32_t* seen_ptr = reinterpret_cast<uint32_t*>(global_seen.data_ptr<int32_t>());

    int threads = 128;
    int blocks = (num_agents + threads - 1) / threads;
    planky_init_states_kernel<<<blocks, threads>>>(ptr, num_agents, map_w, map_h, map_ptr, seen_ptr);

    return states;
}

void planky_teacher_step(
    torch::Tensor observations,
    torch::Tensor actions,
    torch::Tensor states_flat,
    torch::optional<torch::Tensor> dones,
    int map_w, int map_h,
    torch::Tensor astar_g,
    torch::Tensor astar_from,
    torch::Tensor global_map,
    torch::Tensor global_seen
) {
    TORCH_CHECK(observations.is_cuda(), "observations must be on CUDA");
    TORCH_CHECK(actions.is_cuda(), "actions must be on CUDA");
    TORCH_CHECK(states_flat.is_cuda(), "states must be on CUDA");
    TORCH_CHECK(astar_g.is_cuda(), "astar_g must be on CUDA");
    TORCH_CHECK(astar_from.is_cuda(), "astar_from must be on CUDA");
    TORCH_CHECK(global_map.is_cuda(), "global_map must be on CUDA");
    TORCH_CHECK(global_seen.is_cuda(), "global_seen must be on CUDA");
    TORCH_CHECK(observations.dtype() == torch::kUInt8, "observations must be uint8");
    TORCH_CHECK(actions.dtype() == torch::kInt64, "actions must be int64");
    TORCH_CHECK(astar_g.dtype() == torch::kInt16, "astar_g must be int16");
    TORCH_CHECK(astar_from.dtype() == torch::kInt16, "astar_from must be int16");

    int N = observations.size(0);
    int T = observations.size(1);

    const uint8_t* obs_ptr = observations.data_ptr<uint8_t>();
    int64_t* act_ptr = actions.data_ptr<int64_t>();
    PlankyAgentState* state_ptr = reinterpret_cast<PlankyAgentState*>(states_flat.data_ptr<uint8_t>());
    int16_t* astar_g_ptr = astar_g.data_ptr<int16_t>();
    int16_t* astar_from_ptr = astar_from.data_ptr<int16_t>();
    CellCompact* map_ptr = reinterpret_cast<CellCompact*>(global_map.data_ptr<uint8_t>());
    uint32_t* seen_ptr = reinterpret_cast<uint32_t*>(global_seen.data_ptr<int32_t>());

    const bool* dones_ptr = nullptr;
    if (dones.has_value() && dones->defined()) {
        TORCH_CHECK(dones->is_cuda(), "dones must be on CUDA");
        TORCH_CHECK(dones->dtype() == torch::kBool, "dones must be bool");
        dones_ptr = dones->data_ptr<bool>();
    }

    int threads = 128;
    int blocks = (N + threads - 1) / threads;
    planky_step_kernel<<<blocks, threads>>>(obs_ptr, act_ptr, state_ptr, dones_ptr, N, T,
                                            map_w, map_h,
                                            astar_g_ptr, astar_from_ptr,
                                            map_ptr, seen_ptr);
}

// ---------------------------------------------------------------------------
// pybind11 module
// ---------------------------------------------------------------------------

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) {
    m.def("set_config", &planky_set_config, "Upload PlankyEnvConfig to CUDA constant memory");
    m.def("set_roles", &planky_set_roles, "Upload role assignments to CUDA constant memory");
    m.def("init_states", &planky_init_states_impl, "Allocate and initialize planky agent states on GPU (requires map_w, map_h, global_map, global_seen)");
    m.def("teacher_step", &planky_teacher_step, "Run one planky step for all agents");
}
