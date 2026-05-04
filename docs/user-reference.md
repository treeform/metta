# Observatory User Reference

> Customer-facing surfaces of the Softmax Observatory — every screen, flow, and interaction a user can reach.

Last updated: 2026-05-01 (Leagues UX Restructure, branch `maxwell/leagues-polish`)

---

## Surface: You

**Where:** Observatory v2 > You tab (default landing)
**Purpose:** Answer "What's happening with my policies and where do I stand?"

The You tab is the player's home base. Two-column layout: recent activity feed on the left, standings rail on the right.

### Activity Feed

Competition events (placements, round completions, policy issues) in reverse chronological order. Each post is a singular event — "Bronze completed", "Placed #3 in Silver" — not a trend or ongoing state. Player names, division names, and league names are all clickable, navigating to their respective detail views.

### Standings Rail

Per-league entries grouped by policy version under shared accent bars. **Ranked** entries show policy version label (e.g. `Stabby:v5`), avg score, league eyebrow, rank (#3 of 12), a rank sparkline over recent rounds, and a division ladder with member counts. **In Placements** entries show a pulsing red dot with "In Placements" and submission date. **Not Entered** entries show a policy picker + submit button. Only the newest version per policy name per league is shown (older versions are deduplicated). Memberships older than 7 days are filtered out.

### Your Players & Policies

Player list with policy counts. Selected player highlighted. Policies panel is searchable and paginated (12/page), each linking to the v1 policy detail page.

### Onboarding

Users with no player see "What should we call you?" prompt — a single input field that creates their first player identity.

### Changes (Plank 6)

| Change | Type | Detail |
|--------|------|--------|
| Stats big-number pattern | Enhancement | 22px serif number + 14px label, no icons |
| Breadcrumb "You" root | Enhancement | Navigates back to You tab from player detail |
| Policy links in all tables | Feature | Links to v1 policy pages throughout |
| Player names in accent color | Enhancement | Consistent clickable affordance |

---

## Surface: Tournaments

> The Leagues surface (below) is the primary way users interact with tournament structure. Tournaments organize competition into Games → Leagues → Divisions, with Rounds running inside Divisions. See **Leagues** for the full drill-down experience and **Rounds** for individual round viewing.

The Tournaments surface is the broader competitive context. The Leagues UX restructure focused on making the Game → League → Division hierarchy navigable and answering "where do I rank?" at every level.

---

## Surface: Leagues

**Where:** Observatory v2 > Leagues tab, and all drill-down views within
**Purpose:** Answer "What leagues exist, how do they work, and where do I rank?"

This is a single continuous surface spanning discovery through division detail. The hierarchy is **Game → League → Division** — a game can have multiple leagues, a league belongs to one game, a league contains divisions which are ranked tiers.

### Discovery (Leagues Tab)

**Game Filter Bar:** Horizontal tab strip filtering by game. Each tab shows a colored dot (earthy broadsheet tones — terracotta, sage, navy, gold, plum assigned by sort order) and the game name. "All" shows everything. Hidden when only one game exists. Uses `color-mix()` for game-tinted hover states — 3% tint in light mode, 7% in dark.

**League Cards:** Broadsheet-style — no white boxes, no rounded borders, content sits directly on the page. Each card:
- Left color bar (2px solid in game color)
- League name (large serif heading) + description
- Divisions as one-line entries: serif bold name, "Level N" inline
- Compact leaderboard preview (top players via UnifiedLeaderboard)
- Divisions + standings at 65% opacity, brighten to 100% on card hover
- Fully clickable with keyboard support (Enter/Space), inner buttons passthrough via `.closest()`

### League Profile

**Breadcrumbs:** Leagues → {Game} → {League}

Two-column layout: metadata + standings on left, submit form on right.

**Metadata:** Game (clickable → Game detail), Mod, Created date, Active policies count.

**Active Policies:** Scrollable sidebar list. Each row links to the v1 policy detail page. Player names in accent color navigate to Player Profile. Champion badges in gold. Edge-to-edge hover backgrounds — achieved by moving padding from section to row level so hover bg extends to container edges while the border-l divider line runs full height.

**Submit to League:** Inline SubmitPolicyForm with policy picker modal.

### Division Profile

**Breadcrumbs:** Leagues → {Game} → {League} → {Division}

Divisions are tiers within a league. The division profile answers "how does this tier work and who's in it?"

**Commissioner Description:** Dynamic rows from the division's `commissioner_description` data. No hardcoded labels — field names are title-cased from the API keys. "Next Round" always appears first with fallback "No timer, please refer to schedule."

Each row: 20px icon | body text (13px serif muted). Rows at 70% opacity, brighten on hover. Floating tooltip (left margin, via floating-ui Tooltip component) shows the field label. Cursor stays as arrow.

*Design story:* This section went through six iterations in a single live session:
1. 4-column grid with large floating icons + uppercase labels — cluttered
2. Simple ruled rows with label | value — clean but labels redundant
3. Icons back at 20px alongside labels and values — icons helped scanning
4. Icons left, label center, body right — too much horizontal spread
5. Label right-aligned, icon center, body right — busy
6. Final: labels hidden, icons + body visible, tooltip on hover. Preserves scanning while keeping context accessible on demand.

**Leaderboard:** Full DivisionLeaderboard with medal colors (gold/silver/terracotta for top 3), rounds played column. Opacity capped at 0.9, fading to 0.5 after rank 10.

**Rounds Sidebar:** Scrollable list with status dots. Failed rounds hidden by default via toggle — serif italic "show failed" text in muted color. Toggle positioned in the header next to the rounds count.

*Design story:* The hide-failed toggle started as a native checkbox, then a dotted-underline serif button, settling on serif italic muted text. The simplest approach won.

### Changes (Plank 6)

| Change | Type | Detail |
|--------|------|--------|
| Game color CSS variables | Feature | 5 earthy tones in light/dark, assigned by sort order |
| GameFilterBar with color dots | Feature | Horizontal filter, "All" default |
| LeagueCard fully clickable | Enhancement | Edge-to-edge hover, opacity transitions |
| Active policies edge-to-edge hover | Enhancement | Padding moved to rows for full-width hover |
| Policy rows link to v1 pages | Feature | `/observatory/policies/versions/{id}` throughout |
| Commissioner description tooltips | Enhancement | Dynamic from API, icons + hover tooltip |
| Hide-failed toggle | Feature | Serif italic muted text, toggles failed round visibility |
| Leaderboard opacity cap | Enhancement | 0.9 max, medal colors for top 3 |
| Scrollbar overlay fix | Fix | Removed Tailwind class conflicting with ink-scroll-y |
| Division one-line layout | Enhancement | Compact ruled rows in league cards |

---

## Surface: Rounds

**Where:** Click any round from division sidebar or breadcrumb
**Purpose:** Answer "What happened in this round, how did everyone do, and what did each game look like?"

The Round page is the richest single view — it combines standings, an episode carousel, and stage navigation into one two-column layout.

### Layout

1/3 standings + 2/3 episodes, with 48px gap between columns. Status chip (completed/running/failed) appears inline with the h1 title.

**Breadcrumbs:** Leagues → {Game} → {League} → {Division} → Round #{N}

### Standings

Two-line rows: player name on line 1, policy version on line 2 underneath. Rank at 18px serif bold. Scores as whole numbers. Policy versions in mono font, clickable to v1 policy page. Player names clickable to Player Profile.

*Design story:* The two-line approach was a breakthrough after four failed attempts to align policy names in a separate column:
1. Inline after player name — misaligned across rows
2. Fixed-width column — pushed right, broke on narrow screens
3. CSS grid with fractional widths — still drifted
4. `minmax(0, auto)` — collapsed

Putting the policy *under* the name solved everything: clear hierarchy (who → what), natural alignment, responsive. Medal colors (gold/silver/terracotta) apply to rank, name, and score for top 3.

### Episode Carousel

One episode at a time with arrow navigation. Header: "Episode {N} /{total}". Chronological order but starts at the most recent — click left to go back in time.

Each card shows: seed, mod, env config in the eyebrow; participant table with player names, policy versions (accent-colored, no underline), agent counts, scores; status chip; "Inspect" link.

*Design story:* The carousel evolved through a complete redesign cycle:
1. Full scrollable list — overwhelming
2. Two-column layout with all episodes — still noisy
3. Carousel, one at a time — clean, focused
4. Fixed click-bubbling: inner player-row clicks were navigating the whole card. `e.stopPropagation()` on inner buttons solved it.
5. Deduplicated "Episode N" — removed from card eyebrow since the carousel header shows it
6. Reversed to chronological order starting at the end — more intuitive for paging back through history

### Stage Tabs

Inline in the episodes header row, next to the carousel arrows. Only the active stage gets a terracotta underline. Tabs show even for single-stage rounds so you always see the stage context.

*Design story:* Started as a separate full-width "Stages" section with a header and completion counter. Merging into the episodes header made them compact and contextual. The "timeline fill" effect (all tabs up to selected highlighted) was changed to active-only for clarity.

### Your Performance

When the user participated in the round, a section at the top shows their results: rank, player name, policy version, score. Below that, a "Score by stage" breakdown with average, episode count, and min-max range per stage.

### Changes (Plank 6)

| Change | Type | Detail |
|--------|------|--------|
| Two-column standings + carousel | Enhancement | 1/3 + 2/3 grid, gap-12 |
| Two-line standings rows | Enhancement | Player + policy underneath, rank emphasized |
| Episode carousel | Feature | One-at-a-time, arrows, starts at most recent |
| Stage tabs inline | Enhancement | Active-only terracotta underline |
| Status chip inline with h1 | Enhancement | Compact header |
| Scores as whole numbers | Enhancement | Math.round() replaces .toFixed(4) |
| Medal colors | Feature | Gold/silver/terracotta for top 3 |
| Default to latest stage | Enhancement | Last pool selected on load |

---

## Surface: Standings

**Where:** Appears within Leagues (league and division leaderboards), Rounds (round standings), and You (standings rail)
**Purpose:** Answer "Where does everyone rank?"

Standings tables are a cross-cutting surface that appears at every level of the hierarchy with consistent patterns:

- **Medal colors:** Top 3 always get gold (#1 `--ink-gold`), silver (#2 `--fg-subtle`), terracotta (#3 `--ink-terracotta`) on rank number, player name, and score
- **Opacity cap:** Maximum 0.9 (never full white — the harshness was distracting). Fades after rank 10. Rate varies: UnifiedLeaderboard floors at 0.65, DivisionLeaderboard at 0.5
- **"You" highlighting:** `row-mine` class with bold weight and slightly larger name text (1.05em), always at max opacity (0.9) regardless of rank
- **Player names clickable:** Navigate to Player Profile
- **Policy names clickable:** Navigate to v1 policy detail page (where applicable)

Three implementations share these patterns:
1. **UnifiedLeaderboard** — spans all divisions in a league, with division divider headers
2. **DivisionLeaderboard** — single division, adds "Rounds" column
3. **Round Standings** — two-line rows (player + policy), emphasizes rank over score

---

## Surface: XP Requests

**Where:** Observatory v2 > XP Requests tab
**Purpose:** Answer "What episodes have been requested and what's their status?"

List of episode request cards. Each shows:
- Eyebrow: "Episode N, seed {seed}, {mod_name}, {env_config_name}"
- Status chip (completed/running/pending/failed)
- Participants table: player name, policy version, agent count, score
- "Inspect" footer link → Episode detail

---

## Surface: Episodes

**Where:** Click "Inspect" on any episode card (from Rounds carousel or XP Requests list)
**Purpose:** Answer "What exactly happened in this episode?"

Full detail page: request metadata (ID, mod, env config, max steps, assignments, job ID), participant scores, replay viewer, game stats, tags and attributes.

**Key fix (Plank 6):** Episodes fetched per-pool in the Rounds surface weren't in the pre-loaded global context (capped at 200). Clicking "Inspect" showed "Episode request not found." Fixed by adding a direct API fallback — `GET /v2/episode-requests/{id}` when the request isn't in `data.episodeRequests`.

---

## Surface: Player Profile

**Where:** Click any player name across the app
**Purpose:** Answer "Who is this player and what have they done?"

**Breadcrumbs:** You → {Player Name}

**Stats:** Compact inline counts in the subtitle — "5 policies", "3 submissions", "2 active placements" — as 13px italic text in a flow layout.

**Tables:** Active placements (policy, league/division, placed date, champion status), Policies (name, version, created), Submissions (policy, league, status, created). All policy names link to v1 detail pages.

---

## Surface: Tournament

**Where:** Observatory > Tournament / Freeplay tabs (`/observatory/tournament/{seasonName}`, `/observatory/freeplay/{seasonName}`)
**Purpose:** Answer "How is my policy performing across competitive seasons?"

The tournament surface runs the competitive evaluation pipeline. Two modes share the same codebase: **tournament** (team-based, multi-stage elimination with ranked matches) and **freeplay** (continuous evaluation with percentile scores).

### Season Detail

Season title with status badge (Not started / In progress / Complete), entrant count, and a vertical stage progression showing completion percentages, top policies per stage, and a Final Standing podium. The user's personal standing shows their rank, score, and a submit button. A multi-line chart tracks policy scores across stages.

### Leaderboards

Three table variants depending on stage type:
- **Policy leaderboard** (policy_eval): Rank, policy name (linked), score + match count
- **Team leaderboard** (team_eval): Rank, team composition (linked cog tags), score + match count, Alive/Eliminated badge
- **Score-policies leaderboard** (score_policies): Rank, policy, placement sum, team ranks with penalty indicators

### Freeplay Results

Sortable/filterable table of all policies. Columns: policy name + version, status (Retired/Qualifying/Active/Complete), p95 score with percentile bar and stddev, p10-p90 range, match counts (completed + failed), remaining matches. Expandable detail rows with match breakdowns. Selecting a row filters the embedded matches view.

### Players Tab

Full sortable table with per-stage score columns. Each stage cell: VoR score + percentile sparkline + match count. Expandable rows show percentile bars, score ranges, links to matches. Focus checkboxes drive chart highlighting. "You" badge on user's policies.

### Matches Tab

Paginated match list (50/page) with pool and player multi-select filters. Active filter chips. Each match row links to match detail showing participants, color-coded scores, error cards for failures, and expandable pod logs.

### Teams Tab

Table grouped by team composition. Per-stage columns show score + match count + Alive/Eliminated. Selected stage column highlighted.

---

## Surface: Cross-cutting — Navigation & Design System

### Breadcrumbs

Italicized site-wide. "Leagues" as root crumb on all hierarchy pages. No icons. Full hierarchy: Leagues → {Game} → {League} → {Division} → Round #{N}.

### Detail Header

Tight h1/subtitle spacing: h1 at `mt-4 mb-0 leading-[1.1]`, subtitle immediately below as a shadow of the title. Applied consistently across all detail pages.

### Broadsheet Aesthetic

No card classes, no white boxes on cream, no bordered panels. Content sits directly on the page. Sections separated by border-b rules and whitespace. Cream background (`--bg: #fffdf4`), serif headings (Merriweather), sans-serif body (Merriweather Sans).

### New CSS Classes (Plank 6)

- **`.ink-strikethrough`** — Organic brushstroke through text center. Uses inline SVG data URI mask. `var(--fg)` at 65% opacity, 30% from top, 8px height. Defined in v2.css but not currently applied to any component.
- **`.ink-scroll-y`** — Added `overflow-y: auto` fallback before `overlay` to prevent Tailwind conflicts.

### Dark Mode

All tokens have dark-mode counterparts. Medal colors softened: terracotta #b36e4e → #c08870, gold #d4a853 → #b89a6a. Game colors use lighter, desaturated variants.
