---
generated: 2026-04-28
branch: maxwell/social-interactions
---

# Observatory v2 API Reference

All endpoints are proxied through Next.js at `/api/observatory/*`, which adds session-based authentication headers before forwarding to the backend Observatory API.

## League Activity APIs

### GET /v2/divisions/{divisionId}/leaderboard

Fetch the ranked leaderboard for a division.

**Path Parameters:**
- `divisionId` — UUID string

**Query Parameters:**
- `include_recent_rounds` (optional): integer — number of recent rounds to include per entry (e.g., `1`)

**Response:**
```typescript
Array<{
  policy_version_id: string | null;  // UUID
  policy_label: string | null;       // e.g. "Softy:v42"
  player_id: string | null;          // UUID
  player_name: string | null;
  avg_score: number;
  rounds_played: number;
  best_rank: number;
  recent_rounds: Array<{ id: string; rank: number; round_number: number }> | null;
}>
```

**Surfaces:** The Moment feed card (leaderboard table), Division detail view

### GET /v2/league-policy-memberships

Fetch active policy memberships, optionally filtered by division.

**Query Parameters:**
- `division_id` (optional): UUID string — filter to a specific division
- `active_only` (optional): boolean — if true, only return active memberships

**Response:**
```typescript
Array<{
  id: string;                    // UUID
  league: { id: string; name: string };
  division: { id: string; name: string };
  player: { id: string; name: string } | null;
  policy_version: {
    policy: { name: string };
    version: number;
    label: string;
  };
  is_active: boolean;
  is_champion: boolean;
  start_time: string;            // ISO 8601 timestamp
}>
```

**Surfaces:** The Moment feed card (merged entries for unscored players), Your Standings panel, Division detail view

## Post Generation APIs

Each post is a frozen snapshot of a division's leaderboard at a point in time. Generated once daily at 12:34 PM Pacific.

### POST /v2/posts/generate

**Auth:** `TEAM_AUTH` (internal / cron)

Idempotent daily job: creates one post per active division that hasn't been posted today (Pacific time). Each post snapshots the current leaderboard and computes rank changes relative to the previous post for that division.

**What it creates per division:**
1. Snapshot the current leaderboard via `load_division_leaderboard_snapshot()`
2. Resolve policy version labels (`PolicyName:vN`)
3. Look up the previous post for the same division
4. Compute `rank_change` per entry: `previous_rank - current_rank` (positive = climbed, negative = dropped, null = new entry)
5. Store the post with frozen JSONB entries

**Response:** `204 No Content`

### GET /v2/posts

**Auth:** `SUBMITTER_AUTH`

Fetch the feed of posts, reverse chronological.

**Query Parameters:**
- `limit` (optional): integer, default 20, max 100
- `offset` (optional): integer, default 0

**Response:**
```typescript
Array<{
  id: string;                    // PostId (post_UUID)
  division_id: string;           // DivisionId
  division_name: string;
  league_id: string;             // LeagueId
  league_name: string;
  league_created_at: string;     // ISO 8601
  created_at: string;            // ISO 8601 — when this post was generated
  entries: Array<{
    rank: number;
    player_id: string | null;
    player_name: string | null;
    policy_label: string | null; // e.g. "Softy:v93"
    score: number;
    rank_change: number | null;  // +2 = climbed 2, -1 = dropped 1, null = new
    recent_round_id: string | null;
  }>;
}>
```

**Surfaces:** The Moment feed (one card per post)

**Notes:**
- Each post is immutable — scores/ranks are frozen at generation time.
- `rank_change` is relative to the previous post for the same division (not all-time).
- Social interactions attach to `post.id` (PostId) rather than ephemeral division-based IDs.

## Social Interaction APIs (Upcoming)

These endpoints are stubbed in the frontend with optimistic UI. Backend implementation pending.

### GET /v2/posts/{postId}/social

Fetch initial social state for a post.

**Path Parameters:**
- `postId` — UUID string (currently uses the division ID as post identifier)

**Query Parameters:**
- `player_id` — UUID string — the current player, used to determine liked/bookmarked state

**Response:**
```typescript
{
  counts: {
    comments: number;
    likes: number;
    views: number;
  };
  liked: boolean;
  bookmarked: boolean;
  comments: Array<{
    id: string;              // UUID
    parent_id: string | null; // UUID, null for top-level comments
    author_id: string;       // UUID (player ID)
    author_name: string;
    body: string;
    created_at: string;      // ISO 8601 timestamp
  }>;
}
```

**Surfaces:** The Moment feed card (social footer counts, comment section)

### POST /v2/posts/{postId}/view

Record a view. Fired once per session on mount.

**Path Parameters:**
- `postId` — UUID string

**Request Body:**
```typescript
{ player_id: string }  // UUID
```

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (view count)

### POST /v2/posts/{postId}/like

Toggle like on. Optimistic — frontend increments count immediately.

**Path Parameters:**
- `postId` — UUID string

**Request Body:**
```typescript
{ player_id: string }  // UUID
```

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (heart button, like count)

### DELETE /v2/posts/{postId}/like

Toggle like off.

**Path Parameters:**
- `postId` — UUID string

**Query Parameters:**
- `player_id` — UUID string

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (heart button, like count)

### POST /v2/posts/{postId}/bookmark

Toggle bookmark on. No visible count — personal only.

**Path Parameters:**
- `postId` — UUID string

**Request Body:**
```typescript
{ player_id: string }  // UUID
```

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (bookmark button)

### DELETE /v2/posts/{postId}/bookmark

Toggle bookmark off.

**Path Parameters:**
- `postId` — UUID string

**Query Parameters:**
- `player_id` — UUID string

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (bookmark button)

### POST /v2/posts/{postId}/comments

Add a comment or reply.

**Path Parameters:**
- `postId` — UUID string

**Request Body:**
```typescript
{
  body: string;
  parent_id?: string;    // UUID — set for replies, omit for top-level
  player_id: string;     // UUID
}
```

**Response:**
```typescript
{
  id: string;            // UUID
  parent_id: string | null;
  author_id: string;     // UUID
  author_name: string;
  body: string;
  created_at: string;    // ISO 8601 timestamp
}
```

**Surfaces:** The Moment feed card (comment section, comment count)

### DELETE /v2/posts/{postId}/comments/{commentId}

Delete own comment. Also removes all replies to that comment.

**Path Parameters:**
- `postId` — UUID string
- `commentId` — UUID string

**Authorization:** Only the comment's `author_id` may delete it.

**Response:** `204 No Content`

**Surfaces:** The Moment feed card (comment section, comment count)
