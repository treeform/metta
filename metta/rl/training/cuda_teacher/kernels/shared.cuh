#pragma once

#include <cstdint>
#include <climits>

// ---------------------------------------------------------------------------
// Grid dimensions (shared by all CUDA teachers)
// ---------------------------------------------------------------------------
// MAP_W / MAP_H are no longer compile-time constants for planky —
// they are passed as runtime kernel parameters so the kernel works on
// any map size without recompilation.
#define MAX_SPECIAL_CELLS 32
#define MAX_EXPLORE 16
#define ASTAR_MAX_OPEN 512
#define ASTAR_MAX_ITERATIONS 1000
#define BFS_MAX_STACK 2048
#define CUDA_TEACHER_MAX_OBS_CELLS 1024

// ---------------------------------------------------------------------------
// CellCompact: per-cell map data (shared structure)
// ---------------------------------------------------------------------------

struct CellCompact {
    int8_t tag;       // tag value, -1 = no tag / unknown
    uint8_t flags;    // bit 0: has_data, bit 1: group_present
                      // bit 2: reserved for A* visited
                      // bit 3: reserved for BFS visited
                      // bit 4: written_this_step
};

// ---------------------------------------------------------------------------
// Utility functions (shared by all CUDA teachers)
// ---------------------------------------------------------------------------

__device__ __forceinline__ bool agent_done(const bool* dones, int agent_id) {
    return dones != nullptr && dones[agent_id];
}

// World coords <-> map coords (map origin = centre of the buffer)
__device__ __forceinline__ int to_mx(int wx, int map_w) { return wx + map_w / 2; }
__device__ __forceinline__ int to_my(int wy, int map_h) { return wy + map_h / 2; }
__device__ __forceinline__ int to_wx(int mx, int map_w) { return mx - map_w / 2; }
__device__ __forceinline__ int to_wy(int my, int map_h) { return my - map_h / 2; }

__device__ __forceinline__ bool in_map(int mx, int my, int map_w, int map_h) {
    return mx >= 0 && mx < map_w && my >= 0 && my < map_h;
}

__device__ __forceinline__ int manhattan(int x1, int y1, int x2, int y2) {
    int dx = x1 - x2; if (dx < 0) dx = -dx;
    int dy = y1 - y2; if (dy < 0) dy = -dy;
    return dx + dy;
}

// Observation shape mask (matches Nim withinObservationShape / mettagrid circular mask)
__device__ __forceinline__ bool within_obs_shape(int dr, int dc, int rr, int cr) {
    if (rr == 0 && cr == 0) return dr == 0 && dc == 0;
    if (rr == 0) return dr == 0 && (dc < 0 ? -dc : dc) <= cr;
    if (cr == 0) return dc == 0 && (dr < 0 ? -dr : dr) <= rr;
    int64_t rowSq = (int64_t)dr * dr;
    int64_t colSq = (int64_t)dc * dc;
    int64_t rrSq = (int64_t)rr * rr;
    int64_t crSq = (int64_t)cr * cr;
    if (rr == cr) {
        int64_t distSq = rowSq + colSq;
        if (distSq <= rrSq) return true;
        int adr = (dr < 0) ? -dr : dr;
        int adc = (dc < 0) ? -dc : dc;
        return rr >= 2 && distSq == rrSq + 1 && (adr == rr || adc == cr);
    }
    return rowSq * crSq + colSq * rrSq <= rrSq * crSq;
}

// Seen bitfield operations (stride = map_w)
__device__ __forceinline__ bool is_seen_bit(const uint32_t* seen, int mx, int my, int map_w) {
    int bit = my * map_w + mx;
    return (seen[bit / 32] >> (bit % 32)) & 1;
}

__device__ __forceinline__ void set_seen_bit(uint32_t* seen, int mx, int my, int map_w) {
    int bit = my * map_w + mx;
    seen[bit / 32] |= (1u << (bit % 32));
}

__device__ __forceinline__ void clear_seen_bit(uint32_t* seen, int mx, int my, int map_w) {
    int bit = my * map_w + mx;
    seen[bit / 32] &= ~(1u << (bit % 32));
}

// XorShift32 RNG (used by thinky)
__device__ __forceinline__ uint32_t xorshift32(uint32_t* state) {
    uint32_t x = *state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *state = x;
    return x;
}

// Random int in [lo, hi] inclusive (XorShift32 version for thinky)
__device__ __forceinline__ int rand_range(uint32_t* rng, int lo, int hi) {
    uint32_t r = xorshift32(rng);
    return lo + (int)(r % (uint32_t)(hi - lo + 1));
}

// ---------------------------------------------------------------------------
// Nim-compatible xoroshiro128+ RNG (matches Nim stdlib random module exactly)
// ---------------------------------------------------------------------------

struct NimRng {
    uint64_t a0, a1;
};

__device__ __forceinline__ uint64_t nim_rotl(uint64_t x, uint64_t k) {
    return (x << k) | (x >> (64ULL - k));
}

// Matches Nim's proc next*(r: var Rand): uint64
__device__ __forceinline__ uint64_t nim_next(NimRng* r) {
    uint64_t s0 = r->a0;
    uint64_t s1 = r->a1;
    uint64_t result = s0 + s1;
    s1 ^= s0;
    r->a0 = nim_rotl(s0, 55) ^ s1 ^ (s1 << 14);
    r->a1 = nim_rotl(s1, 36);
    return result;
}

// Matches Nim's proc skipRandomNumbers (jump 2^64 steps)
__device__ void nim_skip(NimRng* s) {
    const uint64_t helper[2] = {0xbeac0467eba5facbULL, 0xd86b048b86aa9922ULL};
    uint64_t s0 = 0, s1 = 0;
    for (int i = 0; i < 2; i++) {
        for (int b = 0; b < 64; b++) {
            if (helper[i] & (1ULL << b)) {
                s0 ^= s->a0;
                s1 ^= s->a1;
            }
            nim_next(s);
        }
    }
    s->a0 = s0;
    s->a1 = s1;
}

// Matches Nim's initRand(seed: int64)
__device__ NimRng nim_init_rand(int64_t seed) {
    const int64_t seedFallback0 = 2147483647LL; // int32.high
    if (seed == 0) seed = seedFallback0;
    NimRng r;
    r.a0 = (uint64_t)(seed >> 16);
    r.a1 = (uint64_t)(seed & 0xffff);
    nim_skip(&r);
    nim_next(&r); // discard first value
    return r;
}

// Matches Nim's proc rand(r: var Rand; max: Natural): int → [0, max] inclusive
__device__ __forceinline__ int nim_rand(NimRng* r, int max) {
    if (max == 0) return 0;
    uint64_t m = (uint64_t)max;
    const uint64_t randMax = 0xFFFFFFFFFFFFFFFFULL;
    int iters = 0;
    while (true) {
        uint64_t x = nim_next(r);
        if (x <= randMax - (randMax % m) || iters > 20) {
            return (int)(x % (m + 1));
        }
        iters++;
    }
}

// Random int in [lo, hi] inclusive (convenience wrapper)
__device__ __forceinline__ int rand_range(NimRng* rng, int lo, int hi) {
    return lo + nim_rand(rng, hi - lo);
}

// Cardinal direction arrays (E, W, N, S — matches Nim neighbors() order)
__device__ constexpr int DX[4] = {1, -1, 0, 0};
__device__ constexpr int DY[4] = {0, 0, -1, 1};

// Reconstruct inventory with power features: value + p1*B + p2*B^2
__device__ __forceinline__ int reconstruct_inventory_val(int base, int p1, int p2, int B) {
    int result = (base < 0) ? 0 : base;
    if (B > 1) {
        if (p1 >= 0) result += p1 * B;
        if (p2 >= 0) result += p2 * B * B;
    }
    return result;
}
