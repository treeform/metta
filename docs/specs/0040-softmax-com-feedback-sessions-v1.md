# softmax.com Feedback Sessions v1

> **Status:** Approved **Author:** Yatharth Agarwal **Created:** 2026-04-21

## Summary

An internal feedback system for `softmax.com` that lets Softmax team members create named feedback sessions, open any
page with `?feedback=<sessionId>`, and leave pinned element comments, highlighted text-selection comments, or inline
text edits directly on the site. The first version is explicitly session-based, team-shared, and organized so almost all
feature code lives under a dedicated `feedback/` surface that can be removed later without touching unrelated product
code.

## Problem

The initial draft in [0039-softmax-com-feedback-widget.md](./0039-softmax-com-feedback-widget.md) was directionally
right but still too broad and underspecified in several implementation-shaping ways:

- It mixed together several different interaction models: element comments, inline text edits, profile switching, and
  agent-oriented CLI tooling.
- It left route matching ambiguous, especially for `observatory` pages whose query params often matter.
- It did not settle session permissions, forking behavior, or the UX for unauthenticated and non-team viewers hitting a
  shared `?feedback=` link.
- It proposed a data model that bundled comments and edits together in a way that does not match how they are rendered
  or captured in the browser.

Before implementation, we want a narrower v1 that reflects the actual product decisions we agreed on and keeps the code
organization reversible.

## Solution

Build a first-party feedback system inside `web/softmax.com` with three core concepts:

1. `/feedback` is a dashboard for browsing, renaming, opening, and forking sessions.
2. `?feedback=<sessionId>` activates a floating feedback widget on any page in the app.
3. Feedback is stored as separate element comments, text-selection comments, and text edits, all attached to a named
   session.

**Session model**

- A feedback session has a name, creator, optional parent session (`forkedFromId`), and last active route.
- Any Softmax team member can rename, archive, or unarchive that session.
- Only the session creator can delete that session.
- Other Softmax team members can open that session and add their own marks to it.
- Any mark can only be edited or deleted by the team member who created that mark.
- Any Softmax team member who can see a session can fork it into their own writable copy.

**Dashboard**

- `/feedback` requires auth and Softmax-team membership.
- The page lists sessions with name, people, relative created/updated times, and actions.
- Actions are:
  - `Open`
  - `Fork`
  - `Rename` for any Softmax team member
- `New session` creates a session and sends the user into feedback mode on a page URL.

**Widget activation**

- `?feedback=<sessionId>` is the canonical shareable activation mechanism.
- The active session id is also stored in `sessionStorage` so a same-tab navigation or reload can restore feedback mode
  if the URL temporarily loses the `feedback` query param.
- When the widget restores an active session from `sessionStorage`, it uses `history.replaceState(...)` to put
  `?feedback=<sessionId>` back into the current URL without a navigation.

**Auth and access**

- If a page is opened with `?feedback=<sessionId>` and the viewer is not signed in, the app redirects to
  `/sign-in?redirect_url=<same relative url including feedback param>`.
- If the viewer is signed in but is not a Softmax team member, the page itself still renders, but the feedback widget
  shows a disabled state such as `Not authenticated as Softmax team member`.
- If the viewer is a Softmax team member, the widget renders normally.

**Feedback interactions**

- `Comment` mode: click an element, place a pin, open a popover, and save a prose comment.
- `Comment on text` mode: select text inside a single block/container element, highlight that selection, and save a
  prose comment attached to the quote.
- `Edit` mode: click an element, temporarily edit its text or form value in place, and save a structured
  `{ beforeText, afterText }` record.
- Element comments, text-selection comments, and text edits are separate mechanisms in the UI and separate tables in the
  database.
- The widget also includes:
  - session name
  - `Rename`
  - `Fork`
  - mode toggles for element comments, text comments, and text edits
  - inline comment popovers and highlights on the page instead of a widget-side entry list

## Goals

- [ ] Softmax team members can create, rename, fork, and open feedback sessions from `/feedback`.
- [ ] `?feedback=<sessionId>` activates feedback mode on any `softmax.com` page, including `observatory`.
- [ ] Unauthenticated viewers hitting a shared feedback URL are redirected through sign-in and back to the same page.
- [ ] Signed-in non-team viewers see an explicit disabled-widget state instead of silent failure.
- [ ] Softmax team members can add element comments, text-selection comments, and text edits to any visible session.
- [ ] Team members can only edit or delete marks they authored themselves.
- [ ] Element comments, text-selection comments, and text edits persist in the existing `softmax-com` Postgres database
      through Prisma.
- [ ] Page matching works for pages whose meaningful state lives in query params, while ignoring the `feedback` query
      param itself.
- [ ] The implementation is mostly isolated under a dedicated feedback code surface.

## Non-Goals

- Public or anonymous reviewer access.
- Realtime sync via websockets.
- A dedicated CLI or agent wrapper in v1.
- MCP integration in v1.
- Profile switching / impersonation.
- Rich-text editing.
- Origin-scoped sessions tied to a specific `softmax.com` or ngrok host.

## Design

### Route matching

Feedback attaches to a canonical page route, not a full origin.

Store two related fields:

- `pageUrl`: the exact URL the browser was on when the feedback was created, for audit/debugging context
- `pageRoute`: a canonical route string used for matching and rendering pins

`pageRoute` is defined as:

- `pathname`
- plus a normalized query string
- with query params sorted
- with `feedback` removed
- with `#hash` ignored

This preserves useful query-param distinctions on `observatory` pages without making sessions origin-specific.

### Data model

Use separate tables for sessions, element comments, text-selection comments, and text edits.

```prisma
model FeedbackSession {
  id             String             @id @default(cuid(2))
  name           String
  createdById    String
  createdBy      User               @relation("FeedbackSessionCreator", fields: [createdById], references: [id])
  forkedFromId   String?
  forkedFrom     FeedbackSession?   @relation("FeedbackSessionFork", fields: [forkedFromId], references: [id])
  forks          FeedbackSession[]  @relation("FeedbackSessionFork")
  lastActiveRoute String?
  createdAt      DateTime           @default(now())
  updatedAt      DateTime           @updatedAt
  archivedAt     DateTime?
  comments       FeedbackComment[]
  textComments   FeedbackTextComment[]
  textEdits      FeedbackTextEdit[]
}

model FeedbackComment {
  id             String          @id @default(cuid(2))
  sessionId      String
  session        FeedbackSession @relation(fields: [sessionId], references: [id], onDelete: Cascade)
  authorId       String
  author         User            @relation("FeedbackCommentAuthor", fields: [authorId], references: [id])
  pageRoute      String
  pageUrl        String
  selector       String
  targetText     String?
  rectX          Int
  rectY          Int
  rectWidth      Int
  rectHeight     Int
  viewportWidth  Int
  viewportHeight Int
  body           String
  createdAt      DateTime        @default(now())
  updatedAt      DateTime        @updatedAt

  @@index([sessionId, pageRoute, createdAt])
}

model FeedbackTextEdit {
  id             String          @id @default(cuid(2))
  sessionId      String
  session        FeedbackSession @relation(fields: [sessionId], references: [id], onDelete: Cascade)
  authorId       String
  author         User            @relation("FeedbackTextEditAuthor", fields: [authorId], references: [id])
  pageRoute      String
  pageUrl        String
  selector       String
  targetText     String?
  rectX          Int
  rectY          Int
  rectWidth      Int
  rectHeight     Int
  viewportWidth  Int
  viewportHeight Int
  beforeText     String
  afterText      String
  createdAt      DateTime        @default(now())

  @@index([sessionId, pageRoute, createdAt])
}

model FeedbackTextComment {
  id             String          @id @default(cuid(2))
  sessionId      String
  session        FeedbackSession @relation(fields: [sessionId], references: [id], onDelete: Cascade)
  authorId       String
  author         User            @relation("FeedbackTextCommentAuthor", fields: [authorId], references: [id])
  pageRoute      String
  pageUrl        String
  anchorSelector String
  selectedText   String
  quotePrefix    String
  quoteSuffix    String
  startOffset    Int
  endOffset      Int
  rectX          Int
  rectY          Int
  rectWidth      Int
  rectHeight     Int
  viewportWidth  Int
  viewportHeight Int
  body           String
  createdAt      DateTime        @default(now())
  updatedAt      DateTime        @updatedAt

  @@index([sessionId, pageRoute, createdAt])
}
```

Use `cuid(2)` IDs to stay consistent with the existing `web/softmax.com` Prisma schema.

`User` receives these back-relations:

- `FeedbackSessionCreator`
- `FeedbackCommentAuthor`
- `FeedbackTextCommentAuthor`
- `FeedbackTextEditAuthor`

### API surface

Keep the API local to the website app.

- `GET /api/feedback/sessions`
  - list visible sessions with summary metadata
- `POST /api/feedback/sessions`
  - create a new session
- `PATCH /api/feedback/sessions/[id]`
  - rename or archive a session
- `POST /api/feedback/sessions/[id]/fork`
  - clone a session into a new writable session owned by the caller
- `GET /api/feedback/sessions/[id]/page?pageRoute=...`
  - return current-page element comments, text-selection comments, and text edits together for the widget
- `POST /api/feedback/comments`
  - create a comment
- `PATCH /api/feedback/comments/[id]`
  - edit an element comment body
- `DELETE /api/feedback/comments/[id]`
  - delete an element comment
- `POST /api/feedback/text-comments`
  - create a text-selection comment
- `PATCH /api/feedback/text-comments/[id]`
  - edit a text-selection comment body
- `DELETE /api/feedback/text-comments/[id]`
  - delete a text-selection comment
- `POST /api/feedback/text-edits`
  - create a text edit
- `DELETE /api/feedback/text-edits/[id]`
  - delete a text edit

All `/api/feedback/**` routes require authenticated Softmax-team membership.

### Widget behavior

The widget should mount in both layout trees that matter:

- `src/app/(main)/layout.tsx`
- `src/app/(observatory)/observatory/layout.tsx`

The feature has no true app-wide root layout today, so both entry points need the mount.

The feedback feature should not depend on or special-case the existing `src/proxy.ts` behavior for `observatory`.
`observatory` may already redirect unauthenticated users for unrelated reasons, but feedback activation and widget auth
handling should remain self-contained and work the same way whether the current page is under `observatory` or not.

Implementation notes:

- Use `@medv/finder` to generate stable-enough CSS selectors.
- Use the existing `@floating-ui/react` dependency for popovers rather than importing a larger annotation library.
- Resolve text-selection comments with quote-based re-anchoring inside a single block/container element using
  `anchorSelector`, `selectedText`, `quotePrefix`, `quoteSuffix`, and saved offsets.
- Keep text-selection comments always visibly highlighted on the page and show their comment bodies in inline popovers
  near the highlight rather than in a widget-side list.
- Selected element comments and text-selection comments support body-only edits and deletion directly from their inline
  popovers.
- Selected text edits support reopening for further editing and deletion by the mark author from their inline popovers.
- On successful text edit save, keep an in-memory `{ selector -> afterText }` map and best-effort reapply edits after
  re-renders via `MutationObserver`. The database remains the source of truth.
- Native form controls (`input`, `textarea`, `select`) use value-based editing rather than `contentEditable`.

### Permissions

- Creator:
  - can rename, archive, or unarchive session
  - can create element comments
  - can create text edits
  - can create text-selection comments
  - can edit and delete their own element comments
  - can edit and delete their own text-selection comments
  - can edit and delete their own text edits
  - can delete the session
  - can fork
- Other Softmax team members:
  - can rename, archive, or unarchive session
  - can create element comments
  - can create text-selection comments
  - can create text edits
  - can edit and delete their own element comments
  - can edit and delete their own text-selection comments
  - can edit and delete their own text edits
  - can view other team members' element comments, text-selection comments, and text edits
  - can fork
  - cannot delete the original session

### File organization

Keep almost all new code under feedback-specific paths:

- `web/softmax.com/src/feedback/...`
- `web/softmax.com/src/app/(main)/feedback/...`
- `web/softmax.com/src/app/api/feedback/...`

Only a few thin integration points should live elsewhere:

- widget mounts in the main and observatory layouts
- Prisma schema and migration files
- dependency addition for selector generation

This keeps the feature easy to reason about and relatively easy to remove later.

### Implementation order

Build the feature in this order:

1. Prisma schema, migration, shared feedback server/client helpers, and API contracts
2. `/feedback` dashboard with create, rename, fork, and open flows
3. Client-side feedback bootstrap for `?feedback=` activation, `sessionStorage` restore, and auth/team-state handling
4. Read-only widget rendering for existing element comments, text-selection comments, and text edits
5. Element comment creation flow
6. Text edit creation flow
7. Text-selection comment creation flow
8. Polish, verification, and cleanup

This order intentionally leaves browser-DOM editing until late. The earlier slices give us a usable session model,
stable API shape, and a testable read-only widget before we take on the most failure-prone interaction.

### Testing strategy

Testing should include both targeted automated coverage and autonomous browser validation.

**Automated coverage**

- unit tests for `pageRoute` normalization
- API tests for permission rules:
  - any team member can rename and archive the session
  - only the creator can delete the session
  - any team member can create marks in any visible session
  - only the mark author can edit or delete that mark
  - visible team member can fork
  - non-team caller is denied on feedback APIs
- unit tests for text-selection quote matching and cheap re-anchoring
- typecheck for all new feedback code

**Autonomous browser testing**

- Use `agent-browser` with a persistent profile named `softmax` so authenticated sessions survive across test runs.
- For local authenticated testing, the website must be running with the normal local/ngrok auth setup:
  - working local `softmax-com` Postgres
  - valid `NEXTAUTH_URL`
  - matching GitHub callback URL for the ngrok domain
- The user signs into GitHub once in the persistent browser profile.
- After that, the agent should be able to autonomously test:
  - `/feedback` dashboard load
  - session creation
  - opening a session into `?feedback=...`
  - comment creation on a normal page
  - text-selection comment creation on a normal page
  - text edit creation on a normal page
  - at least one `observatory` page in read-only or authenticated mode, depending on the test account state

This is important because the core risks in this feature are browser interaction, auth redirects, and DOM re-render
behavior, which are not fully covered by route or unit tests alone.

## Open Questions

1. Should `Open` on a session without `lastActiveRoute` always go to `/`, or should the dashboard let the user choose a
   target page first?
2. Do we want archived sessions hidden by default on `/feedback`, or shown with a filter?
3. When we eventually add highlighted text comments, should that be a separate `FeedbackTextComment` table, or should we
   revisit a more generalized anchor model at that point?
