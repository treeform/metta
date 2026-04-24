#include <torch/extension.h>
#include <c10/cuda/CUDAException.h>
#include <c10/cuda/CUDAStream.h>
#include <cuda_runtime.h>
#include <cstdlib>
#include <cstring>

#include "kernels/shared.cuh"
#include "kernels/dinky_decision.cuh"

// ---------------------------------------------------------------------------
// Main kernel: one thread per agent
// ---------------------------------------------------------------------------

__global__ void dinky_step_kernel(
    const uint8_t* __restrict__ obs,     // [N, T, 3] flattened
    int64_t* __restrict__ actions,        // [N]
    DinkyAgentState* __restrict__ states, // [N]
    const bool* __restrict__ dones,       // [N] or nullptr
    int N, int T,
    int map_w, int map_h, int map_slot_capacity,
    DinkyCellCompact* __restrict__ global_map,  // [N * map_h * map_w]
    uint32_t* __restrict__ global_seen,         // [N * ((map_h * map_w + 31) / 32)]
    int32_t* __restrict__ global_map_slots,     // [N * map_h * map_w]
    int32_t* __restrict__ global_map_insert_serial,  // [N * map_h * map_w]
    int32_t* __restrict__ global_map_cell_for_serial,  // [N * map_h * map_w]
    int32_t* __restrict__ global_map_slot_to_cell,  // [N * map_slot_capacity]
    int16_t* __restrict__ global_astar_gscore,  // [N * map_h * map_w]
    uint8_t* __restrict__ global_astar_meta,    // [N * map_h * map_w]
    uint8_t* __restrict__ global_astar_heap,    // [N * DINKY_HEAP_MAX * sizeof(DinkyHeapEntry)]
    uint8_t* __restrict__ global_astar_touched, // [N * DINKY_ASTAR_MAX_EXPAND * 2]
    uint8_t* __restrict__ global_bfs_queue      // [N * (DINKY_BFS_MAX + 1) * 2]
) {
    int agent_id = blockIdx.x * blockDim.x + threadIdx.x;
    if (agent_id >= N) return;

    DinkyAgentState* state = &states[agent_id];

    // Set per-agent map/seen pointers into external tensors
    int seen_stride = (map_h * map_w + 31) / 32;
    state->map  = &global_map[agent_id * map_h * map_w];
    state->seen = &global_seen[agent_id * seen_stride];
    state->map_slots = &global_map_slots[agent_id * map_h * map_w];
    state->map_insert_serial = &global_map_insert_serial[agent_id * map_h * map_w];
    state->map_cell_for_serial = &global_map_cell_for_serial[agent_id * map_h * map_w];
    state->map_slot_to_cell = &global_map_slot_to_cell[agent_id * map_slot_capacity];
    int16_t* astar_gscore = &global_astar_gscore[agent_id * map_h * map_w];
    uint8_t* astar_meta = &global_astar_meta[agent_id * map_h * map_w];
    DinkyHeapEntry* astar_heap = reinterpret_cast<DinkyHeapEntry*>(
        &global_astar_heap[agent_id * DINKY_HEAP_MAX * sizeof(DinkyHeapEntry)]
    );
    uint8_t (*astar_touched)[2] = reinterpret_cast<uint8_t (*)[2]>(
        &global_astar_touched[agent_id * DINKY_ASTAR_MAX_EXPAND * 2]
    );
    uint8_t (*bfs_queue)[2] = reinterpret_cast<uint8_t (*)[2]>(
        &global_bfs_queue[agent_id * (DINKY_BFS_MAX + 1) * 2]
    );
    state->map_w = map_w;
    state->map_h = map_h;
    state->map_slot_capacity = map_slot_capacity;

    // -------------------------------------------------------------------
    // Episode reset
    // -------------------------------------------------------------------
    if (agent_done(dones, agent_id)) {
        DinkyCellCompact* map_buf = state->map;
        uint32_t* seen_buf = state->seen;
        int32_t* map_slots_buf = state->map_slots;
        int32_t* map_insert_serial_buf = state->map_insert_serial;
        int32_t* map_cell_for_serial_buf = state->map_cell_for_serial;
        int32_t* map_slot_to_cell_buf = state->map_slot_to_cell;
        *state = {};
        state->map = map_buf;
        state->seen = seen_buf;
        state->map_slots = map_slots_buf;
        state->map_insert_serial = map_insert_serial_buf;
        state->map_cell_for_serial = map_cell_for_serial_buf;
        state->map_slot_to_cell = map_slot_to_cell_buf;
        state->map_w = map_w;
        state->map_h = map_h;
        state->map_slot_capacity = map_slot_capacity;
        state->first_step = 1;
        state->pos_x = 0; state->pos_y = 0;
        state->step = 0;
        state->num_specials = 0;
        state->preferred_rig = DINKY_SETUP_ORDER[agent_id % DINKY_SETUP_ORDER_LEN];
        state->last_rig_change_step = -DINKY_RIG_CHANGE_COOLDOWN;
        state->seen_hub = 0;
        state->hub_mx = 0; state->hub_my = 0;
        state->num_key_locs = 0;
        state->ship_idx = 0;
        state->troubled_head = 0; state->troubled_count = 0;
        state->num_last_actions = 0;
        state->need_heal = 0;
        state->map_entry_count = 0;
        state->map_table_mask = dinky_nim_table_mask_for_count(0);
        dinky_clear_path(state);

        for (int y = 0; y < map_h; y++)
            for (int x = 0; x < map_w; x++) {
                state->map[y * map_w + x].tag = -1;
                state->map[y * map_w + x].flags = 0;
                state->map[y * map_w + x].territory = -1;
                state->map[y * map_w + x].jflags = 0;
            }
        for (int j = 0; j < seen_stride; j++)
            state->seen[j] = 0;
        for (int j = 0; j < map_h * map_w; j++) {
            state->map_slots[j] = -1;
            state->map_insert_serial[j] = -1;
            state->map_cell_for_serial[j] = -1;
            astar_gscore[j] = INT16_MAX;
        }
        for (int j = 0; j < map_slot_capacity; j++)
            state->map_slot_to_cell[j] = -1;
        for (int j = 0; j < map_h * map_w; j++)
            astar_meta[j] = 0xFF;
        for (int j = 0; j < DINKY_MAX_SPECIAL; j++)
            state->specials[j] = {};

        // Set ship locations to corners (will be updated when hub is found)
        int16_t default_ship[4][2] = {
            {-DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
            {-DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
            {+DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
            {+DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
        };
        for (int i = 0; i < 4; i++) {
            state->ship_locs[i][0] = (int16_t)(map_w / 2 + default_ship[i][0]);
            state->ship_locs[i][1] = (int16_t)(map_h / 2 + default_ship[i][1]);
        }
    }

    const uint8_t* my_obs = &obs[agent_id * T * 3];

    // -------------------------------------------------------------------
    // Step 1: Quick scan for self/position features
    // -------------------------------------------------------------------
    DinkySelfFeatures sf;
    dinky_init_self(&sf);

    int halfW = d_dinky_cfg.obs_half_w;
    int halfH = d_dinky_cfg.obs_half_h;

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
        if (is_self) dinky_parse_self(&sf, feat_id, val);
    }

    // Step 2: Update position
    dinky_update_position(state, &sf);

    // Step 3: Full parse (map + self features)
    dinky_parse_observations(my_obs, T, state, &sf);

    // Step 4: Clear stale visible cells
    dinky_clear_visible_stale(state);

    // Step 5: Increment step
    state->step++;

    // -------------------------------------------------------------------
    // Step 6: Decision tree
    // -------------------------------------------------------------------
    int action = dinky_decide(state, &sf, agent_id, astar_gscore, astar_meta, astar_heap, astar_touched, bfs_queue);

    // Step 7: Stuck prevention
    action = dinky_unstuck(state, action);

    // Step 8: Write output
    actions[agent_id] = (int64_t)action;
}

// ---------------------------------------------------------------------------
// Host-side functions
// ---------------------------------------------------------------------------

namespace {

int dinky_launch_threads() {
    const char* raw = std::getenv("CINKY_CUDA_THREADS");
    if (raw == nullptr || raw[0] == '\0') return 128;
    char* end = nullptr;
    long parsed = std::strtol(raw, &end, 10);
    if (end == raw || parsed < 1) return 128;
    if (parsed > 128) parsed = 128;
    return static_cast<int>(parsed);
}

}  // namespace

void dinky_set_config(
    // Actions
    int act_noop, int act_move_north, int act_move_south,
    int act_move_west, int act_move_east,
    // Feature IDs — self
    int feat_tag, int feat_group, int feat_vibe, int feat_last_action,
    int feat_inv_energy, int feat_inv_energy_p1,
    int feat_inv_hp, int feat_inv_hp_p1,
    int feat_inv_carbon, int feat_inv_carbon_p1,
    int feat_inv_oxygen, int feat_inv_oxygen_p1,
    int feat_inv_germanium, int feat_inv_germanium_p1,
    int feat_inv_silicon, int feat_inv_silicon_p1,
    int feat_inv_heart, int feat_inv_heart_p1,
    int feat_inv_influence, int feat_inv_influence_p1,
    int feat_inv_aligner, int feat_inv_aligner_p1,
    int feat_inv_scrambler, int feat_inv_scrambler_p1,
    int feat_inv_miner, int feat_inv_miner_p1,
    int feat_inv_scout, int feat_inv_scout_p1,
    // Team
    int feat_team_carbon, int feat_team_carbon_p1,
    int feat_team_oxygen, int feat_team_oxygen_p1,
    int feat_team_germanium, int feat_team_germanium_p1,
    int feat_team_silicon, int feat_team_silicon_p1,
    // Cell features
    int feat_remaining_uses,
    int feat_territory_here, int feat_territory_north, int feat_territory_south,
    int feat_territory_west, int feat_territory_east,
    int feat_clipped, int feat_collective,
    // Position
    int feat_lp_east, int feat_lp_west, int feat_lp_north, int feat_lp_south,
    // Tags
    int tag_agent, int tag_wall, int tag_hub, int tag_junction, int tag_ship,
    int tag_carbon_ext, int tag_oxygen_ext, int tag_germanium_ext, int tag_silicon_ext,
    int tag_aligner_station, int tag_scrambler_station,
    int tag_miner_station, int tag_scout_station,
    int tag_cogs, int tag_clips,
    // Obs dims
    int obs_half_w, int obs_half_h, int num_tokens, int token_dim,
    int inventory_token_base
) {
    DinkyEnvConfig cfg = {};

    cfg.act_noop = act_noop;
    cfg.act_move_north = act_move_north; cfg.act_move_south = act_move_south;
    cfg.act_move_west = act_move_west; cfg.act_move_east = act_move_east;

    cfg.feat_tag = feat_tag; cfg.feat_group = feat_group;
    cfg.feat_vibe = feat_vibe; cfg.feat_last_action = feat_last_action;
    cfg.feat_inv_energy = feat_inv_energy; cfg.feat_inv_energy_p1 = feat_inv_energy_p1;
    cfg.feat_inv_hp = feat_inv_hp; cfg.feat_inv_hp_p1 = feat_inv_hp_p1;
    cfg.feat_inv_carbon = feat_inv_carbon; cfg.feat_inv_carbon_p1 = feat_inv_carbon_p1;
    cfg.feat_inv_oxygen = feat_inv_oxygen; cfg.feat_inv_oxygen_p1 = feat_inv_oxygen_p1;
    cfg.feat_inv_germanium = feat_inv_germanium; cfg.feat_inv_germanium_p1 = feat_inv_germanium_p1;
    cfg.feat_inv_silicon = feat_inv_silicon; cfg.feat_inv_silicon_p1 = feat_inv_silicon_p1;
    cfg.feat_inv_heart = feat_inv_heart; cfg.feat_inv_heart_p1 = feat_inv_heart_p1;
    cfg.feat_inv_influence = feat_inv_influence; cfg.feat_inv_influence_p1 = feat_inv_influence_p1;
    cfg.feat_inv_aligner = feat_inv_aligner; cfg.feat_inv_aligner_p1 = feat_inv_aligner_p1;
    cfg.feat_inv_scrambler = feat_inv_scrambler; cfg.feat_inv_scrambler_p1 = feat_inv_scrambler_p1;
    cfg.feat_inv_miner = feat_inv_miner; cfg.feat_inv_miner_p1 = feat_inv_miner_p1;
    cfg.feat_inv_scout = feat_inv_scout; cfg.feat_inv_scout_p1 = feat_inv_scout_p1;
    cfg.feat_team_carbon = feat_team_carbon; cfg.feat_team_carbon_p1 = feat_team_carbon_p1;
    cfg.feat_team_oxygen = feat_team_oxygen; cfg.feat_team_oxygen_p1 = feat_team_oxygen_p1;
    cfg.feat_team_germanium = feat_team_germanium; cfg.feat_team_germanium_p1 = feat_team_germanium_p1;
    cfg.feat_team_silicon = feat_team_silicon; cfg.feat_team_silicon_p1 = feat_team_silicon_p1;
    cfg.feat_remaining_uses = feat_remaining_uses;
    cfg.feat_territory_here = feat_territory_here;
    cfg.feat_territory_north = feat_territory_north;
    cfg.feat_territory_south = feat_territory_south;
    cfg.feat_territory_west = feat_territory_west;
    cfg.feat_territory_east = feat_territory_east;
    cfg.feat_clipped = feat_clipped;
    cfg.feat_collective = feat_collective;
    cfg.feat_lp_east = feat_lp_east; cfg.feat_lp_west = feat_lp_west;
    cfg.feat_lp_north = feat_lp_north; cfg.feat_lp_south = feat_lp_south;

    cfg.tag_agent = tag_agent; cfg.tag_wall = tag_wall;
    cfg.tag_hub = tag_hub; cfg.tag_junction = tag_junction; cfg.tag_ship = tag_ship;
    cfg.tag_carbon_ext = tag_carbon_ext; cfg.tag_oxygen_ext = tag_oxygen_ext;
    cfg.tag_germanium_ext = tag_germanium_ext; cfg.tag_silicon_ext = tag_silicon_ext;
    cfg.tag_aligner_station = tag_aligner_station; cfg.tag_scrambler_station = tag_scrambler_station;
    cfg.tag_miner_station = tag_miner_station; cfg.tag_scout_station = tag_scout_station;
    cfg.tag_cogs = tag_cogs; cfg.tag_clips = tag_clips;

    cfg.obs_half_w = obs_half_w; cfg.obs_half_h = obs_half_h;
    cfg.num_tokens = num_tokens; cfg.token_dim = token_dim;
    cfg.inventory_token_base = inventory_token_base;

    cudaMemcpyToSymbol(d_dinky_cfg, &cfg, sizeof(DinkyEnvConfig));
}

// Agent state initialization kernel
__global__ void dinky_init_states_kernel(
    DinkyAgentState* states, int N,
    int map_w, int map_h, int map_slot_capacity,
    DinkyCellCompact* global_map,
    uint32_t* global_seen,
    int32_t* global_map_slots,
    int32_t* global_map_insert_serial,
    int32_t* global_map_cell_for_serial,
    int32_t* global_map_slot_to_cell,
    int16_t* global_astar_gscore,
    uint8_t* global_astar_meta
) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    DinkyAgentState* s = &states[i];

    *s = {};
    s->first_step = 1;
    s->pos_x = 0; s->pos_y = 0;
    s->step = 0;
    s->num_specials = 0;
    s->preferred_rig = DINKY_SETUP_ORDER[i % DINKY_SETUP_ORDER_LEN];
    s->last_rig_change_step = -DINKY_RIG_CHANGE_COOLDOWN;
    s->seen_hub = 0;
    s->hub_mx = 0; s->hub_my = 0;
    s->num_key_locs = 0;
    s->ship_idx = 0;
    s->troubled_head = 0; s->troubled_count = 0;
    s->num_last_actions = 0;
    s->need_heal = 0;
    s->map_entry_count = 0;
    s->map_table_mask = dinky_nim_table_mask_for_count(0);
    s->map_slot_capacity = map_slot_capacity;
    dinky_rng_init(s, i);
    dinky_clear_path(s);

    // Set runtime map dimensions and external buffer pointers
    s->map_w = map_w;
    s->map_h = map_h;
    int seen_stride = (map_h * map_w + 31) / 32;
    s->map  = &global_map[i * map_h * map_w];
    s->seen = &global_seen[i * seen_stride];
    s->map_slots = &global_map_slots[i * map_h * map_w];
    s->map_insert_serial = &global_map_insert_serial[i * map_h * map_w];
    s->map_cell_for_serial = &global_map_cell_for_serial[i * map_h * map_w];
    s->map_slot_to_cell = &global_map_slot_to_cell[i * map_slot_capacity];
    int16_t* astar_gscore = &global_astar_gscore[i * map_h * map_w];
    uint8_t* astar_meta = &global_astar_meta[i * map_h * map_w];

    for (int y = 0; y < map_h; y++)
        for (int x = 0; x < map_w; x++) {
            s->map[y * map_w + x].tag = -1;
            s->map[y * map_w + x].flags = 0;
            s->map[y * map_w + x].territory = -1;
            s->map[y * map_w + x].jflags = 0;
        }
    for (int j = 0; j < seen_stride; j++)
        s->seen[j] = 0;
    for (int j = 0; j < map_h * map_w; j++) {
        s->map_slots[j] = -1;
        s->map_insert_serial[j] = -1;
        s->map_cell_for_serial[j] = -1;
        astar_gscore[j] = INT16_MAX;
    }
    for (int j = 0; j < map_slot_capacity; j++)
        s->map_slot_to_cell[j] = -1;
    for (int j = 0; j < map_h * map_w; j++)
        astar_meta[j] = 0xFF;
    for (int j = 0; j < DINKY_MAX_SPECIAL; j++)
        s->specials[j] = {};

    // Default ship locations (relative to map center)
    int16_t default_ship[4][2] = {
        {-DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
        {-DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
        {+DINKY_SPAWN_SHIP_OFFSET, -DINKY_SPAWN_SHIP_OFFSET},
        {+DINKY_SPAWN_SHIP_OFFSET, +DINKY_SPAWN_SHIP_OFFSET},
    };
    for (int j = 0; j < 4; j++) {
        s->ship_locs[j][0] = (int16_t)(map_w / 2 + default_ship[j][0]);
        s->ship_locs[j][1] = (int16_t)(map_h / 2 + default_ship[j][1]);
    }
}

torch::Tensor dinky_init_states_impl(
    int num_agents, torch::Device device,
    int map_w, int map_h, int map_slot_capacity,
    torch::Tensor global_map,
    torch::Tensor global_seen,
    torch::Tensor global_map_slots,
    torch::Tensor global_map_insert_serial,
    torch::Tensor global_map_cell_for_serial,
    torch::Tensor global_map_slot_to_cell,
    torch::Tensor global_astar_gscore,
    torch::Tensor global_astar_meta
) {
    TORCH_CHECK(global_map.is_cuda(), "global_map must be on CUDA");
    TORCH_CHECK(global_seen.is_cuda(), "global_seen must be on CUDA");
    TORCH_CHECK(global_map_slots.is_cuda(), "global_map_slots must be on CUDA");
    TORCH_CHECK(global_map_insert_serial.is_cuda(), "global_map_insert_serial must be on CUDA");
    TORCH_CHECK(global_map_cell_for_serial.is_cuda(), "global_map_cell_for_serial must be on CUDA");
    TORCH_CHECK(global_map_slot_to_cell.is_cuda(), "global_map_slot_to_cell must be on CUDA");
    TORCH_CHECK(global_astar_gscore.is_cuda(), "global_astar_gscore must be on CUDA");
    TORCH_CHECK(global_astar_meta.is_cuda(), "global_astar_meta must be on CUDA");

    int64_t bytes = (int64_t)num_agents * sizeof(DinkyAgentState);
    auto options = torch::TensorOptions().dtype(torch::kUInt8).device(device);
    auto states = torch::empty({bytes}, options);

    DinkyAgentState* ptr = reinterpret_cast<DinkyAgentState*>(states.data_ptr<uint8_t>());
    DinkyCellCompact* map_ptr = reinterpret_cast<DinkyCellCompact*>(global_map.data_ptr<uint8_t>());
    uint32_t* seen_ptr = reinterpret_cast<uint32_t*>(global_seen.data_ptr<int32_t>());
    int32_t* map_slots_ptr = global_map_slots.data_ptr<int32_t>();
    int32_t* map_insert_serial_ptr = global_map_insert_serial.data_ptr<int32_t>();
    int32_t* map_cell_for_serial_ptr = global_map_cell_for_serial.data_ptr<int32_t>();
    int32_t* map_slot_to_cell_ptr = global_map_slot_to_cell.data_ptr<int32_t>();
    int16_t* astar_gscore_ptr = global_astar_gscore.data_ptr<int16_t>();
    uint8_t* astar_meta_ptr = global_astar_meta.data_ptr<uint8_t>();

    int threads = dinky_launch_threads();
    int blocks = (num_agents + threads - 1) / threads;
    cudaStream_t stream = at::cuda::getCurrentCUDAStream();
    dinky_init_states_kernel<<<blocks, threads, 0, stream>>>(
        ptr,
        num_agents,
        map_w,
        map_h,
        map_slot_capacity,
        map_ptr,
        seen_ptr,
        map_slots_ptr,
        map_insert_serial_ptr,
        map_cell_for_serial_ptr,
        map_slot_to_cell_ptr,
        astar_gscore_ptr,
        astar_meta_ptr
    );
    C10_CUDA_KERNEL_LAUNCH_CHECK();

    return states;
}

void dinky_teacher_step(
    torch::Tensor observations,
    torch::Tensor actions,
    torch::Tensor states_flat,
    torch::optional<torch::Tensor> dones,
    int map_w, int map_h, int map_slot_capacity,
    torch::Tensor global_map,
    torch::Tensor global_seen,
    torch::Tensor global_map_slots,
    torch::Tensor global_map_insert_serial,
    torch::Tensor global_map_cell_for_serial,
    torch::Tensor global_map_slot_to_cell,
    torch::Tensor global_astar_gscore,
    torch::Tensor global_astar_meta,
    torch::Tensor global_astar_heap,
    torch::Tensor global_astar_touched,
    torch::Tensor global_bfs_queue
) {
    TORCH_CHECK(observations.is_cuda(), "observations must be on CUDA");
    TORCH_CHECK(actions.is_cuda(), "actions must be on CUDA");
    TORCH_CHECK(states_flat.is_cuda(), "states must be on CUDA");
    TORCH_CHECK(global_astar_heap.is_cuda(), "global_astar_heap must be on CUDA");
    TORCH_CHECK(global_astar_touched.is_cuda(), "global_astar_touched must be on CUDA");
    TORCH_CHECK(global_bfs_queue.is_cuda(), "global_bfs_queue must be on CUDA");
    TORCH_CHECK(observations.dtype() == torch::kUInt8, "observations must be uint8");
    TORCH_CHECK(actions.dtype() == torch::kInt64, "actions must be int64");

    int N = observations.size(0);
    int T = observations.size(1);

    const uint8_t* obs_ptr = observations.data_ptr<uint8_t>();
    int64_t* act_ptr = actions.data_ptr<int64_t>();
    DinkyAgentState* state_ptr = reinterpret_cast<DinkyAgentState*>(states_flat.data_ptr<uint8_t>());
    DinkyCellCompact* map_ptr = reinterpret_cast<DinkyCellCompact*>(global_map.data_ptr<uint8_t>());
    uint32_t* seen_ptr = reinterpret_cast<uint32_t*>(global_seen.data_ptr<int32_t>());
    int32_t* map_slots_ptr = global_map_slots.data_ptr<int32_t>();
    int32_t* map_insert_serial_ptr = global_map_insert_serial.data_ptr<int32_t>();
    int32_t* map_cell_for_serial_ptr = global_map_cell_for_serial.data_ptr<int32_t>();
    int32_t* map_slot_to_cell_ptr = global_map_slot_to_cell.data_ptr<int32_t>();
    int16_t* astar_gscore_ptr = global_astar_gscore.data_ptr<int16_t>();
    uint8_t* astar_meta_ptr = global_astar_meta.data_ptr<uint8_t>();
    uint8_t* astar_heap_ptr = global_astar_heap.data_ptr<uint8_t>();
    uint8_t* astar_touched_ptr = global_astar_touched.data_ptr<uint8_t>();
    uint8_t* bfs_queue_ptr = global_bfs_queue.data_ptr<uint8_t>();

    const bool* dones_ptr = nullptr;
    if (dones.has_value() && dones->defined()) {
        TORCH_CHECK(dones->is_cuda(), "dones must be on CUDA");
        TORCH_CHECK(dones->dtype() == torch::kBool, "dones must be bool");
        dones_ptr = dones->data_ptr<bool>();
    }

    int threads = dinky_launch_threads();
    int blocks = (N + threads - 1) / threads;
    cudaStream_t stream = at::cuda::getCurrentCUDAStream();
    dinky_step_kernel<<<blocks, threads, 0, stream>>>(
        obs_ptr,
        act_ptr,
        state_ptr,
        dones_ptr,
        N,
        T,
        map_w,
        map_h,
        map_slot_capacity,
        map_ptr,
        seen_ptr,
        map_slots_ptr,
        map_insert_serial_ptr,
        map_cell_for_serial_ptr,
        map_slot_to_cell_ptr,
        astar_gscore_ptr,
        astar_meta_ptr,
        astar_heap_ptr,
        astar_touched_ptr,
        bfs_queue_ptr
    );
    C10_CUDA_KERNEL_LAUNCH_CHECK();
}

// ---------------------------------------------------------------------------
// pybind11 module
// ---------------------------------------------------------------------------

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) {
    m.def("set_config", &dinky_set_config, "Upload DinkyEnvConfig to CUDA constant memory");
    m.def("init_states", &dinky_init_states_impl, "Allocate and initialize dinky agent states on GPU");
    m.def("teacher_step", &dinky_teacher_step, "Run one dinky step for all agents");
}
