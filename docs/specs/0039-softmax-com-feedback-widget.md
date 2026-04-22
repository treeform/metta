# softmax.com In-Product Feedback Widget

> **Status:** Draft **Author:** Yatharth Agarwal **Created:** 2026-04-21

> **Superseded note:** This draft is no longer the implementation plan. Ignore this file for new work and use
> [0040-softmax-com-feedback-sessions-v1.md](./0040-softmax-com-feedback-sessions-v1.md) instead.

## Summary

An in-product feedback layer for `softmax.com` that lets Softmax team members (CEO, reviewers) click any element on any
page — local, ngrok-exposed, or production — to leave pinned comments and inline text edits. Feedback is persisted to
the existing `softmax-com` Postgres database, scoped to named sessions, and shareable by URL. A coding agent (Claude
Code) reads comments and edits programmatically and applies them to the source files. The aim is to close the loop from
"stakeholder sees something they want changed" to "agent makes the change" without any copy/paste, screenshots, or
out-of-band tooling.

## Problem

Today there is no good way for non-engineer Softmax team members to give feedback on the website in a form a coding
agent can act on directly:

- Verbal/Slack feedback requires the engineer to translate intent into selectors, files, and diffs — lossy and slow.
- Screenshots + markup tools (Pastel, Markup.io, BugHerd) are paid, live outside the product, and the agent still has
  to be manually fed the comments by a human.
- The obvious OSS option — [Stagewise](https://github.com/stagewise-io/stagewise) — is single-user, localhost-only: its
  toolbar posts to `localhost:3100`, which the CEO's browser cannot reach. It is designed for a solo dev's inner loop,
  not multi-reviewer feedback.
- OSS feedback widgets (Feedback Fin, Quackback, Astuto) are "click-a-button-open-a-form" widgets without element
  pinning, inline editing, or an agent-consumable output.

## Solution

A small, first-party feedback layer built into `web/softmax.com` using its existing auth, DB, and ngrok setup.

**User-visible behavior:**

1. A team member creates a feedback session at `/feedback/sessions/new` — giving it a name like "Homepage redo v2".
2. The session returns a shareable URL like `https://yatharth-softmax-dot-com-3002.ngrok.app/team?feedback=sess_abc123`.
3. Anyone on the team opens that URL. If logged in and a Softmax team member, a floating feedback toolbar appears. If
   not, it is invisible (no prod impact for external visitors even if `?feedback=...` is in the URL).
4. Shift-click any element on any page within the session → pin drops → choose "Comment" or "Edit text".
    - "Comment" opens a textarea for freeform notes.
    - "Edit text" toggles `contentEditable` on the clicked element so they can retype it in place.
5. All pins render on the page for everyone viewing the same session, regardless of author.
6. A dropdown in the toolbar switches the acting reviewer profile (`?as=<userId>`) — useful when the CEO isn't near a
   browser and Yatharth wants to record feedback on his behalf.
7. `/feedback/sessions` lists all sessions.

**Agent flow (the critical piece):**

- `GET /api/feedback/sessions/:id` returns full JSON: comments, edits, replies, selectors, page URLs, before/after text.
- A small wrapper CLI (`metta feedback show <session-id>`) invokes that endpoint and prints structured output.
- The agent grep/Edits the source based on `selector + before + after`, shows a diff, applies it.

## Goals

- [ ] Softmax team members can create and share feedback sessions via URL.
- [ ] Shift-click-to-pin comment UX works on every page of softmax.com in dev and prod.
- [ ] Inline text edits are captured as structured `{ selector, before, after }` records, not just prose.
- [ ] All data persists to the existing `softmax-com` Postgres DB through Prisma.
- [ ] Gated by existing `isSoftmaxTeamMember` check — no new auth system.
- [ ] Widget only renders for team members; zero visual or bundle impact for external visitors.
- [ ] `GET /api/feedback/sessions/:id` returns JSON a coding agent can consume without a browser.
- [ ] Profile switcher lets a team member record comments as if posted by another team member (no privacy gate since
      internal-only).
- [ ] Sharing a session URL to another team member drops them straight into the active session with the widget live.

## Non-Goals

- Public/external reviewer access. This is Softmax-team-only; no anon mode, no magic links for outside users.
- Screenshot capture in v1. Revisit in v2 once we pick a blob store (S3? Postgres bytea? Cloudflare R2?).
- Reply threads and "resolved" state in v1. Comments are a flat list keyed by session.
- MCP server integration in v1. The REST endpoint + CLI wrapper is enough for the agent; MCP is a v2 polish.
- Persistence of visual overlays after page reload. The DB is the truth; what shows on the rendered page is
  best-effort re-application.
- A "publish these edits" button. The agent applying edits to source files is explicitly a human-in-the-loop dev
  action, not a one-click publish from the CEO.
- Rich-text formatting edits (bold, links, etc.) in v1. Plain text only.

## Design

### Stack context

`web/softmax.com` is a Next.js App Router app (`src/app/`) with Prisma + Postgres (local DB `softmax-com`, prod in AWS),
NextAuth with a GitHub provider, and IDs generated via `cuid(2)`. External access already goes through ngrok domains
like `yatharth-softmax-dot-com-<port>.ngrok.app` — see `skills/do.local-softmax-com-website-auth/SKILL.md` for the
canonical setup. `isSoftmaxTeamMember` is derived from the `GitHubTeamMember` table on sign-in.

### Data model

Added to `web/softmax.com/prisma/schema.prisma`:

```prisma
model FeedbackSession {
  id          String            @id @default(cuid(2))
  name        String
  baseUrl     String            // e.g., "https://softmax.com" or the ngrok domain the creator used
  createdById String
  createdBy   User              @relation("FeedbackSessionCreator", fields: [createdById], references: [id])
  createdAt   DateTime          @default(now())
  archivedAt  DateTime?
  comments    FeedbackComment[]
}

model FeedbackComment {
  id              String          @id @default(cuid(2))
  sessionId       String
  session         FeedbackSession @relation(fields: [sessionId], references: [id], onDelete: Cascade)
  authorId        String
  author          User            @relation("FeedbackCommentAuthor", fields: [authorId], references: [id])
  recordedById    String?         // set when a team member used profile-switcher
  recordedBy      User?           @relation("FeedbackCommentRecorder", fields: [recordedById], references: [id])
  pageUrl         String          // full URL as visited, including query string
  pagePath        String          // pathname only, for grouping
  selector        String          // CSS selector generated by @medv/finder
  xpath           String?
  rectX           Int
  rectY           Int
  rectWidth       Int
  rectHeight      Int
  viewportWidth   Int
  viewportHeight  Int
  body            String          // freeform prose
  edits           FeedbackEdit[]
  createdAt       DateTime        @default(now())
}

model FeedbackEdit {
  id         String          @id @default(cuid(2))
  commentId  String
  comment    FeedbackComment @relation(fields: [commentId], references: [id], onDelete: Cascade)
  kind       String          // "text" in v1; future: "css", "attribute"
  selector   String
  before     String
  after      String
  createdAt  DateTime        @default(now())
}
```

The `User` model gets three back-relations (`FeedbackSessionCreator`, `FeedbackCommentAuthor`,
`FeedbackCommentRecorder`).

### Auth

Every `/api/feedback/**` route calls the existing helper that returns `{ userId, isSoftmaxTeamMember }` from the
NextAuth session. Non-team-members get a 403. There is no separate feedback auth.

For the profile switcher: `?as=<userId>` is respected only when the acting session user is a team member. The
posted comment stores both `authorId` (the impersonated user) and `recordedById` (the real acting user) so we have an
honest audit trail without blocking the UX.

### Widget

Lives at `src/components/feedback/FeedbackWidget.tsx`, injected once at the app root layout. Renders only when:

- The current user is a Softmax team member (server-side check surfaced via a context), AND
- Either `NODE_ENV === 'development'` OR a `?feedback=<sessionId>` query param is present.

This means zero visual or bundle footprint for external production visitors, and zero data is leaked — the widget
literally returns `null` for them. The script is still tree-shaken in production if the auth context says no.

**Widget chrome:** a small floating pill in the bottom-right with:

- Session name + session switcher dropdown
- Profile switcher dropdown (team members only)
- Toggle "comment mode" vs "edit mode"
- List of pins on the current page
- "New session" and "View all" links

**Pin interaction:**

- In comment mode: shift-click an element, a pin drops, a popover opens with a textarea, save → POST to
  `/api/feedback/comments`.
- In edit mode: shift-click an element, that element becomes `contentEditable = 'true'` in place, focus it, snapshot
  `innerText` as `before`. On blur or Enter: snapshot `innerText` as `after`, POST a comment with an attached
  `FeedbackEdit`, set `contentEditable = 'false'`.

**Stable selectors:** pull in [`@medv/finder`](https://github.com/antonmedv/finder) (~3KB). It generates minimal CSS
selectors preferring `id` → `data-testid` → `tag + class + nth-child`. Stored verbatim in `FeedbackComment.selector`.
The agent uses this later to find the element in the source.

**React re-render problem:** when the CEO edits an `<h1>` that React owns, React will clobber the text on its next
render. Two layers of defense:

1. The DB is the truth. The edit is POSTed on blur *before* any re-render matters. The visual revert doesn't lose
   data.
2. For UX polish during the session, the widget keeps an in-memory map `{ selector → latestAfterText }` and uses a
   `MutationObserver` to re-apply pending edits after each paint. This is best-effort and explicitly not depended on
   for correctness.

**Native inputs** (`<input>`, `<textarea>`, `<select>`): widget detects these and listens to `change` instead of
toggling `contentEditable`, then stores `before`/`after` the same way.

### Session-sharing URL

`?feedback=<sessionId>` on any page activates the widget in that session. Switching sessions just rewrites the query
param — no navigation. The widget pulls all comments for the session and renders pins only for those whose `pagePath`
matches the current page.

### Agent read path

- `GET /api/feedback/sessions` — list sessions visible to caller
- `GET /api/feedback/sessions/:id` — full JSON including all comments and edits
- `GET /api/feedback/sessions/:id/changes` — filtered to just the structured `FeedbackEdit` rows, grouped by
  `pagePath` and `selector`, with the freeform comment body attached for context

CLI wrapper: a small script in `web/softmax.com/src/scripts/feedback.ts` callable as
`pnpm -C web/softmax.com feedback show <session-id>`. Prints JSON to stdout. The agent reads this, greps the source
for each `{ pagePath, selector, before }`, and proposes diffs.

### File list (implementation map)

- `web/softmax.com/prisma/schema.prisma` — add 3 models
- `web/softmax.com/prisma/migrations/<ts>_add_feedback_tables/` — generated migration
- `web/softmax.com/src/app/api/feedback/sessions/route.ts` — `GET`, `POST`
- `web/softmax.com/src/app/api/feedback/sessions/[id]/route.ts` — `GET`, `PATCH` (archive)
- `web/softmax.com/src/app/api/feedback/sessions/[id]/changes/route.ts` — `GET` (agent-shaped)
- `web/softmax.com/src/app/api/feedback/comments/route.ts` — `POST`
- `web/softmax.com/src/app/feedback/sessions/page.tsx` — list UI
- `web/softmax.com/src/app/feedback/sessions/new/page.tsx` — create UI
- `web/softmax.com/src/app/feedback/sessions/[id]/page.tsx` — per-session overview (comments list, jump-to-page)
- `web/softmax.com/src/components/feedback/FeedbackWidget.tsx` — the toolbar
- `web/softmax.com/src/components/feedback/useFeedbackSession.ts` — hook
- `web/softmax.com/src/components/feedback/selector.ts` — wraps `@medv/finder`
- `web/softmax.com/src/lib/feedback/auth.ts` — route guard
- `web/softmax.com/src/scripts/feedback.ts` — CLI wrapper

### UI sketches (textual)

```
┌────────────────────────────────── softmax.com (any page) ─────────────────────────────────┐
│                                                                                           │
│   [normal page content, pins overlaid as small numbered circles near commented elements]  │
│                                                                                           │
│                                                             ┌──────────────────────────┐  │
│                                                             │  📝 Homepage redo v2  ▾  │  │
│                                                             │  acting as: Yatharth  ▾  │  │
│                                                             │  [ Comment ]  [ Edit ]   │  │
│                                                             │  3 pins on this page     │  │
│                                                             │  · · ·                   │  │
│                                                             └──────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────────────────────────┘

Pin popover (on click):
┌───────────────────────────┐
│ #2 · Yatharth · 2m ago    │
│ ────────────────────────  │
│ "make this heading tighter│
│  and lowercase"           │
│ ────────────────────────  │
│ edit: "Our Team" →        │
│       "the team"          │
└───────────────────────────┘
```

## Rejected alternatives

Kept here so a future agent or reviewer does not have to re-walk this decision tree.

**Stagewise (OSS, ~5k stars)** — the closest fit and genuinely good for solo inner-loop work. Rejected because its
toolbar is hardcoded to post to `localhost:3100`, which the CEO's browser cannot reach. Tunneling port 3100 over ngrok
would work but exposes an unauthenticated RPC endpoint that drives the host's coding agent — a security non-starter.
Built for one developer on their own machine, not multi-reviewer workflows.

**Pastel / Markup.io (paid, closed source)** — iframe-based comment overlays on arbitrary URLs. Rejected because
(a) paid, (b) Next.js CSP/X-Frame-Options likely break the iframe, (c) comments live in their DB and reach our agent
only via copy/paste or a human-operated export, defeating the "agent reads directly" requirement.

**BugHerd / Marker.io (paid, closed source)** — JS-snippet overlays on the real page with GitHub/Linear integration.
Rejected on cost (~$39/mo/user), on vendor lock-in, and because the data model is bug-tracker-shaped (issues, severity,
assignees) rather than editor-session-shaped.

**Ruttl (paid, closed source)** — commenting + inline CSS/text editing. Rejected on cost and because the edits are
stored as CSS overrides in Ruttl's DB, not as structured diffs usable by an agent against the source.

**Feedback Fin / Quackback / Astuto (OSS)** — all are "click-a-button, open-a-form" feedback widgets without element
pinning or inline editing. Category-mismatch; would need as much custom work as building this ourselves.

**Hypothesis (`h`, OSS, self-hostable)** — mature web-annotation layer with an API. Rejected because it is built
around text-selection annotation (not element-pinning), self-hosting requires a Python/Postgres stack parallel to
softmax.com, and inline editing isn't in-model.

**DIY widget + disk persistence** (earlier option in the design conversation) — widget posts to `/api/feedback` on the
Next.js server, which writes one JSON file per comment to `feedback/` on disk. Rejected because: CEO feedback on prod
softmax.com has nowhere to write to disk persistently, local-only files aren't shareable by URL, and there is no
native way to present a list of sessions or switch between them.

**GitHub Issues as backend** — widget POSTs to the GitHub API with a `ceo-feedback` label. Rejected because: requires a
PAT in the server env with issue-write scope, tightly couples product-level feedback to the engineering repo's issue
tracker, no natural session concept, and mixing CEO prose into the dev backlog is organizationally messy.

**Visual editors that write code back (Onlook, Builder.io)** — these are "Figma for React" tools that persist edits as
source changes directly. Rejected because v1 explicitly wants human-in-the-loop: the CEO suggests, the agent proposes,
the engineer approves. Tools that auto-rewrite source files skip the review step we want.

## Open Questions

1. **Pin rendering fidelity** — when the page layout has changed since a pin was dropped (e.g. the selector now resolves
   to a different element, or doesn't resolve at all), what does the widget show? Options: (a) show the pin at the
   stored coords with a "unresolved" warning, (b) hide it, (c) show it in a sidebar "orphaned pins" list. Lean (a).
2. **Screenshot capture in v1?** — html2canvas is ~50KB gzipped and flaky on CSS features like `position: fixed` and
   cross-origin images. Deferring to v2 unless someone pushes back.
3. **Cross-page session view** — when someone opens the session overview page, do we show pins grouped by page (good for
   the agent) or as a single time-ordered feed (good for humans reviewing progress)? Likely both: page-grouped by
   default, with a "timeline" toggle.
4. **Production widget activation** — should production softmax.com render the widget for team members unconditionally,
   or only when `?feedback=<id>` is present? Lean: only when the query param is present, to keep the prod site visually
   untouched for regular team browsing.
5. **Prod vs local session scoping** — a session created against ngrok and a session created against prod share a DB.
   Should `baseUrl` restrict which ngrok/prod host can view the session, or is any host fine as long as `pagePath`
   matches? Lean: no restriction; `baseUrl` is informational only.
6. **Agent-side change application** — do we ship a helper skill / CLI that, given a session id, proposes a PR with all
   the edits applied? Out of scope for v1 per Non-Goals but worth tracking.
7. **What about deletes/edits of comments?** — v1 probably only needs create. Even archive-session is optional. Confirm.

## Implementation checklist for the next session

Assume a fresh agent picking this up. The conversation that produced this spec is gone; everything needed should be
here.

1. Read `skills/do.local-softmax-com-website-auth/SKILL.md` for the local softmax.com server + ngrok setup, and to
   understand the existing auth model (GitHub NextAuth, `GitHubTeamMember`, `isSoftmaxTeamMember`).
2. Read `web/softmax.com/prisma/schema.prisma` for the existing `User` model and ID conventions (`cuid(2)`).
3. Start local server per skill, verify `/api/health` and `/api/auth/providers` against your ngrok domain.
4. Add the three Prisma models, generate a migration with a descriptive name, run it against the local DB.
5. Add the route guard helper, then build the four API routes.
6. Build the widget as a client component, injected at the app root layout, gated on team membership + activation
   criteria (dev mode or `?feedback=<id>`).
7. Wire `@medv/finder` for selector generation (`pnpm -C web/softmax.com add @medv/finder`).
8. Build session list + create + per-session overview pages.
9. Add the CLI wrapper and smoke-test it against a populated session.
10. Test end-to-end on ngrok: open the page in a second browser/profile, create a session, share the URL, comment
    from that second profile, verify the first profile sees the pin.
11. Do NOT commit with any `try/except`-style hiding of errors — let bad states crash (per repo non-negotiables).
12. Graphite stack convention: one branch for the migration + models + API, a second for the widget + pages, per
    `gt log short` review-size norms.
