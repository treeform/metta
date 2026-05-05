---
generated: 2026-04-29
branch: maxwell/social-interactions-v2
---

# Observatory v2 User Reference

## Viewing League Activity

### The Moment Feed

**Location:** You tab, left column

**What the user sees:** A reverse-chronological feed of social-media-style post cards, one per division. Each card follows a Twitter/X layout: a 40px circular avatar ("SR" initials) top-left, with all content in a right column.

**Name row:** "Softmax Reporter" (bold) · @softmax-reporter · compact relative timestamp (e.g., "1d", "2h", "just now" — no "ago" suffix, Twitter-style). Timestamp is derived from the same source as the feed sort order (latest round's `completed_at` or `started_at`), so displayed times are always consistent with post position.

**Body:** Two lines of plain text (var(--fg), no color emphasis):
- League name and division name (both clickable links to their detail views)
- "Started 1d" — compact relative timestamp from the league's creation date

**Leaderboard table:** Ranked list showing #, Player name, and Score. Only entries with completed rounds appear. Player names in red/gold for top 3. Clicking a player name navigates to the player detail view.

**Table styling:**
- Header: ink color at 80% opacity, 95% border, 500 weight, uppercase
- Top 3 rows: medal colors across the full row — #1 gold (var(--ink-gold)), #2 silver (var(--ink-silver)), #3 bronze (var(--ink-terracotta))
- User's own policy rows: bold (700 weight)
- Row dividers: subtle warm-tinted lines (20% terracotta)
- Remaining rows: warm-tinted text via color-mix with terracotta

**Rank changes:** When a previous post exists for the same division, each policy shows a rank change indicator next to the rank number:
- **Green up arrow + number** (e.g., ▲2) — policy climbed 2 positions since last post
- **Red down arrow + number** (e.g., ▼1) — policy dropped 1 position
- **No indicator** — rank unchanged, or policy is new to the standings
- Rank changes are computed by the backend at post generation time (frozen, not live)

**Social footer:** Five evenly-spaced buttons across the card bottom:
1. **Comment** (speech bubble) — toggles threaded comment section below the card; icon fills when active
2. **Share** (upload arrow) — opens a popover with four options:
   - Copy image — captures the card as a PNG (excludes social footer and comments) and copies to clipboard
   - Download image — saves the card as "softmax-post.png"
   - Share on X — opens X/Twitter intent with Observatory URL
   - Share on Facebook — opens Facebook share dialog with Observatory URL
3. **Like** (heart) — toggles red fill, increments/decrements count
4. **Bookmark** (flag) — toggles ink fill, no visible count
5. **Views** (bar chart) — displays view count, not interactive

Counts display only when greater than zero.

**Comment section** (below card, visible when comment button toggled):
- Threaded comments with author name (bold), body, and relative timestamp
- "Reply" link on each comment opens an inline reply input
- "Delete" link appears only on your own comments (matched by player ID)
- Replies are indented with a left border
- Bottom input: text field with "Add a comment…" placeholder and "Post" button
- Submit via Enter key or Post button

**Clicking the card** navigates to the division detail view.

**States:**
- **Loading:** centered italic "Loading…" text
- **Empty:** dashed border box with "No league data yet. Standings appear after rounds complete."
- **Populated:** full card with avatar, name row, body, leaderboard table, and social footer

### The Moment Header

**Location:** Above the feed card

**What the user sees:**
- "The Moment" in 32px serif font, inline with today's date in 13px italic serif (e.g., "Apr 28, 2026"), baseline-aligned with zero gap to first card

### Your Standings

**Location:** You tab, right column sidebar

**What the user sees:** "Your Standings" heading in 18px italic serif, followed by league cards showing the player's current tournament standings. For each policy name in each league, only the newest version is shown (e.g. if Stabby:v1, v4, and v5 are all active in a league, only Stabby:v5 appears). This is because leaderboard scores are aggregated per-player — all versions of the same policy from the same player produce identical rank and score — so showing older versions would be redundant.

**Deduplication:** Per league, per policy name, only the highest version number is kept. If a player has Stabby:v5 in League A and Stabby:v1 in League B (different leagues), both appear.

**Card variants:**
- **Ranked** — player has an active placement in a division. Shows policy version label (e.g. `Stabby:v5`), avg score (right-aligned), league eyebrow, rank (#1 of 5), trend arrow, and division chip.
- **In Placements** — player has a pending/processing submission. Shows policy version label, league eyebrow, pulsing red dot with "In Placements", and submission date.
- **Not Entered** — league exists but player hasn't submitted. Shows league eyebrow, policy picker dropdown, and submit button.

**Grouping:** Cards sharing the same policy version (e.g. `Stabby:v5` entered in 3 leagues) are grouped under one continuous accent bar with the same color. The policy name shows only on the first card — subsequent cards in the group show only the league/division details, with no gap between them.

**Sort order:** Ranked cards first, then In Placements, then Not Entered. Within ranked: grouped by policy name alphabetically, newest version first (v5 before v4). Within each version group: scored divisions first, then "Awaiting first round", then alphabetically by league name.

Each card/group has a colored left border accent (deterministic per policy version ID for groups, per league ID for ungrouped cards).

**"Awaiting first round"** text is right-aligned to match the score column on scored cards.

**All policy names** across the Observatory (standings, player detail, division detail, round detail, league detail, submissions list, members list) are clickable links to `/observatory/policies/versions/{id}`.

**States:**
- **Loading:** pulse-animated skeleton cards
- **Empty:** dashed border box with "No leagues yet."

### Player Creation (First-Time)

**Location:** You tab, shown when no players exist for the account

**What the user sees:** Welcome prompt centered on screen.
- Heading: "What should we call you?"
- Subtext: "Pick a player name. This is what shows up on cards, leaderboards, and league activity."
- Text input with placeholder "e.g. dinky"
- "Create player" button

**Validation:** Name cannot be empty or whitespace-only. Button disabled until valid input.

**States:**
- **Idle:** empty input, disabled button
- **Saving:** button shows "Saving…", input disabled
- **Error:** red error text below the input

**Next:** After creation, redirects to You tab with new player selected.

### No Player Selected

**Location:** You tab, shown when players exist but none selected

**What the user sees:** "Select a player from the top-right dropdown." in muted italic text.

## Loading States

### Full Page Skeleton

**Location:** Shown while initial data loads on any tab

**What the user sees:** A two-column layout matching the You tab:
- **Left column:** Header placeholder, then two stacked card skeletons each with 40px avatar circle, name row bars, body line bars, table header + rows with staggered widths, and 5 social button circles
- **Right column:** Two standing card skeletons with colored left accent borders

All elements use pulse animation on a muted surface background.
