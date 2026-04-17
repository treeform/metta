# Softmax Auth Consolidation Roadmap

> **Status:** In Progress **Author:** Codex **Created:** 2026-04-09 **Updated:** 2026-04-09

## Summary

This spec captures the current state of the Softmax auth consolidation work and proposes the next implementation
phases to reach the target model: softmax.com as the canonical user login surface, softmax-cli as the canonical client
auth library, and Observatory as the place that owns credentials, resolves requests into a single `AuthContext`, and
enforces authorization. The immediate priority changed after the initial draft: before introducing fine-grained scopes,
we first removed the remaining normal-user dependence on softmax.com `machineToken` issuance for CLI login and
Observatory browser-session flows. It is intended as a follow-up roadmap to `0008-auth.md`, which describes the
broader auth system and historical baseline.

## Problem

We are partway through the auth migration, but not done.

The backend now has most of the normalization machinery we wanted:

- Requests resolve into a single principal-shaped `AuthContext` with `subject_type`, `subject_id`, `credential_id`,
  and scopes.
- Local credentials have replaced the old service-account table and can represent both user and player principals.
- Route auth is policy-based instead of being hand-wired per token type.
- Player credentials can already upload policy zips and submit policy versions to tournaments.

That is substantial progress, but the system is still split in important ways:

- The split between softmax.com login and Observatory credentials is much smaller than before, but not gone.
  softmax.com no longer needs to mint `machineToken`s for normal CLI login or Observatory surface sessions, yet
  compatibility validation for older callers still exists in softmax.com.
- Policies are still user-owned objects. A player credential can act on behalf of the owning user, but the resulting
  policy-version records do not yet preserve durable player provenance.
- Scope support exists structurally, but not semantically. The only built-in scope today is `write`, so we do not yet
  have the fine-grained permission model described in the target design.
- Client UX is still incomplete. softmax-cli and cogames can mint a player token, but the broader player-scoped
  day-to-day workflow still needs polish and clearer first-class product support.
- The UI and docs still describe player credentials as read-only even though the backend already allows the initial
  player-submitter flow.

The main risk is that we stop after building the normalization layer and never finish the product-facing migration. That
would leave us with a better internal auth core, but still multiple overlapping auth stories at the user and client
layers.

## Solution

Treat the current work as phase one of a larger migration and complete the remaining steps in a strict order:

1. Finish the player-submission vertical on top of the existing `AuthContext` system.
2. Move normal user API credentials toward Observatory-owned credentials instead of softmax.com `machineToken`s`.
3. Add real route-level scopes and start using them for new workflows.
4. Remove the remaining legacy compatibility paths once the replacement flows are in active use.

The key design rule is unchanged: adding a new auth-enabled workflow should not require adding a new auth path. It
should mean issuing the right credential, resolving it into `AuthContext`, and attaching the correct policy and scope
checks to the route.

## Goals

- [ ] Normal user, player, and automation flows all resolve through the same backend principal model.
- [x] Player credentials support the intended upload and submission workflows as a supported product surface, not an
      incidental backend capability.
- [x] Policy-version records preserve the acting principal so we know whether an upload was performed by a user or by a
      specific player.
- [ ] New route authorization is expressed through `AuthPolicy` and explicit scopes instead of token-origin-specific
      conditionals.
- [x] softmax.com remains the canonical login surface, but Observatory becomes the canonical owner of Observatory API
      credentials.
- [ ] Legacy service-account and inherited-owner compatibility paths can be removed after migration.

## Non-Goals

- Replacing softmax.com as the identity provider.
- Building a full OAuth2 or OIDC provider as part of this roadmap.
- Changing proto schemas or unrelated public API contracts.
- Making every stored resource principal-owned immediately if user ownership plus principal provenance is sufficient.
- Solving every internal service-to-service auth case before the user and player flows are complete.

## Design

### Current Implemented State

The following pieces are already in place:

- `AuthContext` and `AuthPolicy` support normalized principals, player principals, optional auth, scope checks, and
  route-level capability flags.
- The `credentials` table can represent user and player credentials with expiry, revocation, subject identity, and
  prefixes like `usr_` and `ply_`.
- Observatory-issued user credentials now inherit the owner's Softmax team eligibility during auth resolution, so
  internal team-only backend routes can authenticate with Observatory credentials instead of requiring a distinct
  softmax.com `machineToken` path just to satisfy `require_softmax_team_member`.
- Player management routes can create players, mint long-lived player credentials, and mint short-lived player login
  tokens.
- User-scoped Observatory credentials can list players and mint player login tokens on behalf of the owning user.
- The stats and tournament submission routes already admit player principals for the upload-and-submit path.
- softmax.com now exchanges logged-in user sessions for Observatory credentials in the CLI login flow and the
  Observatory surface session-token flow instead of minting new `machineToken` rows.
- softmax.com compatibility auth now understands Observatory credentials in `/api/validate` and `/api/whoami` so
  downstream clients can migrate without another auth path.
- Route coverage is enforced so every FastAPI route has an explicit auth policy.

This means the backend core is no longer the primary blocker. The remaining work is mostly scope design, player-facing
workflow polish, and removal of transitional compatibility paths.

### Recommended Ownership Model

The shortest path is:

- Keep policies user-owned for now.
- Add actor provenance to policy-version creation records.

This is better than immediately converting policies into fully principal-owned objects because:

- the current schema already assumes `Policy.user_id`,
- most read paths and ownership checks are still keyed by user,
- the player use case we want immediately is "this player acted on behalf of this user", not "this policy belongs only
  to a player and has no owning user".

The upload provenance we should preserve on new policy versions is:

- nullable `player_id`

That gives us durable auditability for the player-upload case without forcing a broad ownership migration on the
critical path.

If, later, we decide that policies themselves should become principal-owned, we can do that as a separate migration
after the player workflows and scope model are stable.

### Phase 1: Finish The Player Submitter Vertical

This should be the next milestone.

Backend work:

- [x] Preserve acting principal metadata when a policy version is created through the upload flow.
- [x] Treat policy-version upload provenance as the durable audit record for now; do not add separate submission
  provenance yet.
- [x] Review "my" and read-after-write routes and allow player principals where the intended semantics are "show me the
  resources created by or visible to my owner account" or "show me the resources created by this acting player".
- [x] Make ownership and visibility checks intentionally use either owner-user semantics or actor-principal semantics.
  Do not leave them as incidental `user.id` comparisons.

Frontend and client work:

- [x] Update the Observatory credentials UI to describe player credentials as capable of upload and submission.
- [x] Add a supported player-session flow in softmax-cli and cogames so a user can select a player, mint a short-lived
  player token, and use that token for subsequent commands without manual token juggling.
- [x] Ensure `/whoami` and any client-facing status commands clearly surface the active `subject_type`, `subject_id`,
  and owner user.

Success criteria:

- [ ] A user can create a player, mint a player token, upload a policy, and submit it to a season through supported
  CLI and web flows.
- [x] The resulting policy-version records retain enough data to answer "which player uploaded this?" later.

### Phase 2: Consolidate User Credential Issuance Into Observatory

This is the phase we chose to pull forward ahead of real scopes. It is now mostly complete: normal user access for CLI
login and Observatory browser-session flows no longer depends on softmax.com `machineToken` issuance, but the
compatibility cleanup is not done yet.

Target direction:

- softmax.com continues to own user identity and login.
- Observatory owns Observatory API credentials.
- softmax-cli continues to be the canonical client library that drives login and stores tokens locally.

Migration steps:

- [x] Add an exchange flow where a logged-in softmax.com session can request an Observatory credential instead of a
      softmax.com `machineToken`.
- [x] Update the CLI login flow to store Observatory-issued user credentials for Observatory and cogames access.
- [x] Update Observatory surface session-token flows to use Observatory credentials rather than softmax.com
      `machineToken`s.
- [x] Keep `/api/validate` and `/api/whoami` as transitional compatibility layers so downstream clients can validate
      Observatory credentials while they migrate.
- [ ] Remove the remaining legacy `machineToken` compatibility paths after downstream callers have moved.

Success criteria:

- [x] Normal user API access no longer depends on softmax.com `machineToken` rows.
- [x] softmax.com handles authentication, but Observatory is the source of truth for Observatory API credentials.

### Phase 3: Introduce Real Scopes

The current scope model is structurally ready but semantically too coarse. We intentionally deferred this until after
the machine-token dependency removal so we could finish the credential-authority consolidation first.

Initial scope set:

- `policy.write`
- `submission.write`
- `player.read`
- `player.token.create`
- `credential.read`
- `credential.write`
- `admin.bedrock.read`

Rules:

- New routes should prefer `required_scopes=...` over broad write-only access.
- The old `write` scope can remain temporarily as a migration alias, but new credentials should be issued with the new
  scopes once the routes support them.
- Team/admin capability should remain a separate concept from fine-grained route scopes. Do not collapse all privileged
  access into a single scope string.

Success criteria:

- The auth layer can reject a credential for missing `submission.write` even if it is otherwise a valid credential.
- A player credential can be narrowly authorized for player-scoped submission without implicitly gaining all write
  access.

### Phase 4: Remove Legacy Paths

After the new flows are live:

- [x] Remove remaining meaning and references for `inherit_owner` credentials, including the legacy schema field and
  UI/API surface.
- Remove remaining code paths that treat old service-account behavior as a first-class mode.
- Remove the remaining softmax.com `machineToken` compatibility validation paths for Observatory APIs.
- Delete stale UI and docs that describe player credentials or Observatory credentials using the old model.

This phase should happen only after the replacement flows are exercised in real usage.

## Open Questions

1. Should policy resources remain user-owned with actor provenance, or do we want a second-phase migration to make them
   fully principal-owned?
2. For read routes like "my policy versions", should a player principal see the owner's full policy set, only policies
   created by that player, or both via separate filters?
3. Should the new fine-grained scopes live as a closed enum in code, or should credentials store arbitrary strings with
   validation only at issuance time?
4. Do we want a dedicated Observatory-issued session credential type for browser surfaces, or should browser-adjacent
   sessions reuse the same user-credential model as CLI flows?
5. Which internal service-to-service flows still genuinely need the trusted-header path, and which can migrate onto
   normal credentials once scope support exists?
