/**
 * Re-exports generated API types from the internal OpenAPI spec.
 *
 * Usage:
 *   import type { PolicyRow, JobRequest } from '@/lib/api'
 *
 * To regenerate after backend OpenAPI changes:
 *   metta dev generate-api-types
 *
 * The website-local `pnpm run generate-api-types` command only refreshes the
 * website TypeScript artifacts. Backend schema changes can also require
 * regenerating other repo artifacts such as CoGames generated models, so use
 * the repo-level command above as the canonical path.
 *
 * Some types below apply `Required<>` or override individual fields because
 * the generated OpenAPI spec marks Pydantic defaults as optional, or uses
 * `additionalProperties: {}` → `unknown` for dict fields.  As the backend
 * spec improves (roadmap step 9), these overrides can be removed.
 */

import type { components, operations } from "./generated/schema";

// Shorthand for all component schemas
export type Schemas = components["schemas"];
export type Operations = operations;

// Utility: make `user` field required-but-nullable (Pydantic always returns it)
type WithUser<T extends { user?: Schemas["UserRow"] | null }> = Omit<
  T,
  "user"
> & {
  user: Schemas["UserRow"] | null;
};

// ── User ────────────────────────────────────────────────────────────────
export type UserRow = Schemas["UserRow"];

// ── Admin ───────────────────────────────────────────────────────────────
export type AdminUserReportRow = Omit<
  Schemas["AdminUserReportRow"],
  | "name"
  | "email"
  | "is_softmax_team_member"
  | "discord_id"
  | "created_at"
  | "first_policy_upload_at"
  | "last_policy_upload_at"
  | "first_tournament_submission_at"
  | "last_tournament_submission_at"
> & {
  name: string | null;
  email: string | null;
  is_softmax_team_member: boolean | null;
  discord_id: string | null;
  created_at: string | null;
  first_policy_upload_at: string | null;
  last_policy_upload_at: string | null;
  first_tournament_submission_at: string | null;
  last_tournament_submission_at: string | null;
};
export type AdminUserDetailResponse = Omit<
  Schemas["AdminUserDetailResponse"],
  "user"
> & {
  user: AdminUserReportRow;
};
export type AdminUserPolicyRow = Schemas["AdminUserPolicyRow"];
export type AdminUserPolicySeason = Schemas["AdminUserPolicySeason"];
export type AdminUsersReportResponse = Omit<
  Schemas["AdminUsersReportResponse"],
  "users"
> & {
  users: AdminUserReportRow[];
};

// ── Policies ────────────────────────────────────────────────────────────
export type PolicyRow = WithUser<Schemas["PolicyRow"]>;
export type PolicyVersionRow = WithUser<Schemas["PolicyVersionRow"]>;
export type PoliciesResponse = {
  entries: PolicyRow[];
  total_count: number;
};
export type PolicyVersionsResponse = {
  entries: PolicyVersionRow[];
  total_count: number;
};

// ── Episodes ────────────────────────────────────────────────────────────
export type EpisodeWithTags = {
  id: string;
  replay_url: string | null;
  thumbnail_url: string | null;
  attributes: Record<string, any>;
  eval_task_id: string | null;
  created_at: string;
  tags: Record<string, string>;
  avg_rewards: Record<string, number>;
  job_id: string | null;
};
export type EpisodeQueryRequest = Schemas["EpisodeQueryRequest"];
export type EpisodeQueryResponse = {
  episodes: EpisodeWithTags[];
};
export type EpisodePolicyStat = Schemas["EpisodePolicyStat"];

// ── Jobs ────────────────────────────────────────────────────────────────
export type JobStatus = Schemas["JobStatus"];
export type JobPolicyVersionSummary = Schemas["JobPolicyVersionSummary"];
export type JobEpisodeInfo = {
  replay_url: string | null;
  attributes: Record<string, any> | null;
  policy_stats: EpisodePolicyStat[];
};
export type JobRequest = Omit<
  WithUser<Schemas["JobRequestResponse"]>,
  "episode" | "job" | "result"
> & {
  episode?: JobEpisodeInfo | null;
  job: Record<string, any>;
  result: Record<string, any> | null;
};
export type JobMatchInfo = Schemas["JobMatchInfo"];

// ── Stats ───────────────────────────────────────────────────────────────
export type AgentStatsDetail = Schemas["AgentStatsDetail"];
export type PolicyStatsDetail = Schemas["PolicyStatsDetail"];
export type EpisodeStatsResponse = Schemas["EpisodeStatsResponse"];

// ── Tournament ──────────────────────────────────────────────────────────
export type PolicyVersionSummary = Schemas["PolicyVersionSummary"];
export type LeaderboardEntry = Schemas["LeaderboardEntry"];
export type ScorePoliciesLeaderboardEntry =
  Schemas["ScorePoliciesLeaderboardEntry"];
export type FreeplayDetails = {
  user_id: string;
  matches_remaining: number;
  last_match_at: string | null;
  entered_at: string | null;
  pool: string;
  failed: number;
  retired: boolean;
};
export type FreeplayResultEntry = {
  leaderboard: LeaderboardEntry;
  freeplay: FreeplayDetails;
};
export type StageLeaderboardType =
  operations["get_stage_leaderboard_by_type_tournament_seasons__season_name__leaderboard__leaderboard_type___pool_name__get"]["parameters"]["path"]["leaderboard_type"];
export type StageLeaderboardQuery = NonNullable<
  operations["get_stage_leaderboard_by_type_tournament_seasons__season_name__leaderboard__leaderboard_type___pool_name__get"]["parameters"]["query"]
>;
export type SeasonLeaderboardQuery = NonNullable<
  operations["get_leaderboard_tournament_seasons__season_name__leaderboard_get"]["parameters"]["query"]
>;
export type SeasonTeamsQuery = NonNullable<
  operations["get_teams_tournament_seasons__season_name__teams_get"]["parameters"]["query"]
>;
export type PoolInfo = Schemas["PoolInfo"];
export type PoolMembership = Schemas["PoolMembership"];
export type PolicySummary = Schemas["PolicySummary"];
export type SeasonSummary = Schemas["SeasonSummary"];
export type SeasonDetail = Schemas["SeasonDetail"];
export type SeasonVersionInfo = Schemas["SeasonVersionInfo"];
export type SeasonMatchSummary = Schemas["MatchResponse"];
export type SeasonMatchPlayerSummary = Schemas["MatchPlayerInfo"];
export type SubmissionResponse = Schemas["SubmitResponse"];
export type MembershipHistoryEntry = Schemas["MembershipHistoryEntry"];
export type HomeRankedPolicySummary = Schemas["HomeRankedPolicySummary"];
export type MyHomeSummary = Omit<Schemas["MyHomeSummary"], "has_submission"> & {
  has_submission: boolean;
};
export type TopPerformingSeasonPolicyRow = {
  policy_id: string;
  policy_version_id: string;
  policy_name: string | null;
  policy_version: number | null;
  entered_at: string;
  rank: number | null;
  score: number | null;
};
export type TopPerformingPoliciesBySeasonEntry = {
  season_name: string;
  season_ref: string;
  season_display_name: string;
  season_version: number;
  canonical: boolean;
  best_rank: number | null;
  latest_submission: string | null;
  total_policy_count: number;
  policies: TopPerformingSeasonPolicyRow[];
};
export type ProgressResponse = Omit<
  Schemas["TeamTournamentProgress"],
  "stage_flow"
> & {
  stage_flow: NonNullable<Schemas["TeamTournamentProgress"]["stage_flow"]>;
};
export type StageStats = Schemas["StageStats"];
export type TeamSummary = Schemas["TeamSummary"];
export type TeamCogSummary = Schemas["TeamCogSummary"];

// ── Assay ──────────────────────────────────────────────────────────────
export type AssayRunResponse = Schemas["AssayRunResponse"];
export type AssayResultsResponse = Schemas["AssayResultsResponse"];
export type AssayStatus = Schemas["AssayStatus"];
export type AxisScore = Schemas["AxisScore"];
export type MissionMetrics = Schemas["MissionMetrics"];

// ── SQL (not in generated spec — routes have include_in_schema=False) ──
export type TableInfo = {
  table_name: string;
  column_count: number;
  row_count: number;
};
export type TableSchema = {
  table_name: string;
  columns: Array<{
    name: string;
    type: string;
    nullable: boolean;
    default: string | null;
    max_length: number | null;
  }>;
};
export type SQLQueryRequest = {
  query: string;
};
export type SQLQueryResponse = {
  columns: string[];
  rows: any[][];
  row_count: number;
};
export type AIQueryRequest = {
  description: string;
};
export type AIQueryResponse = {
  query: string;
};

// ── Lineage overview ────────────────────────────────────────────────────
export type PolicyRanking = Schemas["PolicyRanking"];
export type PolicyVersionScore = Schemas["PolicyVersionScore"];

// ── Credentials ─────────────────────────────────────────────────────────
export type CredentialResponseBase = Schemas["CredentialResponseBase"];
export type CredentialCreateResponse = Schemas["CredentialCreateResponse"];

// ── Players ─────────────────────────────────────────────────────────────
export type PlayerResponse = Schemas["PlayerResponse"];
export type PlayerCredentialResponseBase =
  Schemas["PlayerCredentialResponseBase"];
export type PlayerCredentialCreateResponse =
  Schemas["PlayerCredentialCreateResponse"];

// ── Observatory V2 ─────────────────────────────────────────────────────
export type V2SchemaResponse = Schemas["V2SchemaResponse"];
export type V2SchemaColumn = Schemas["V2SchemaColumn"];
export type V2SchemaForeignKey = Schemas["V2SchemaForeignKey"];
export type V2SchemaTable = Schemas["V2SchemaTable"];
export type V2EnvConfigRow = Schemas["V2EnvConfigRow"];
export type V2EnvConfigDetail = Schemas["V2EnvConfigDetail"];
export type V2PolicyVersionRow = Schemas["V2PolicyVersionRow"];
export type ContainerImageResponse = Schemas["ContainerImageResponse"];
export type GamePublic = Schemas["GamePublic"];
export type ModPublic = Schemas["ModPublic"];
export type ModEnvConfigPublic = Schemas["ModEnvConfigPublic"];
export type CoworldPublic = Schemas["CoworldPublic"];
export type CoworldUploadResponse = Schemas["CoworldUploadResponse"];
export type LeaguePublic = Schemas["LeaguePublic"];
export type DivisionPublic = Schemas["DivisionPublic"];
export type LeagueSubmissionPublic = Schemas["LeagueSubmissionPublic"];
export type LeaguePolicyMembershipPublic =
  Schemas["LeaguePolicyMembershipPublic"];
export type CompetitionEventPublic = Schemas["CompetitionEventPublic"];
export type V2EpisodeRequestRow = Schemas["V2EpisodeRequestRow"];
export type RoundPublic = Schemas["RoundPublic"];
export type RoundListPublic = Schemas["RoundListPublic"];
export type PolicyPoolPublic = Schemas["PolicyPoolPublic"];
export type PolicyPoolEntryPublic = Schemas["PolicyPoolEntryPublic"];
export type PoolDetailPublic = Schemas["PoolDetailPublic"];
export type RoundResultPublic = Schemas["RoundResultPublic"];
export type RoundDetailPublic = Schemas["RoundDetailPublic"];
export type LeaderboardEntryPublic = Schemas["LeaderboardEntryPublic"];
export type PostPublic = Schemas["PostPublic"];
export type PostEntryPublic = Schemas["PostEntryPublic"];
export type LeaderboardRecentRoundPublic =
  Schemas["LeaderboardRecentRoundPublic"];
export type DivisionLadderEntryPublic = Schemas["DivisionLadderEntryPublic"];
export type PlayerPublic = Schemas["PlayerPublic"];
export type PolicyVersionPublic = Schemas["PolicyVersionPublic"];
export type V2CreateGameRequest = Schemas["V2CreateGameRequest"];
export type V2CreateModRequest = Schemas["V2CreateModRequest"];
export type V2CreateModEnvConfigRequest =
  Schemas["V2CreateModEnvConfigRequest"];
export type V2CreateLeagueRequest = Schemas["V2CreateLeagueRequest"];
export type V2CreateDivisionRequest = Schemas["V2CreateDivisionRequest"];
export type V2CreateLeagueSubmissionRequest =
  Schemas["V2CreateLeagueSubmissionRequest"];
export type V2CreateLeaguePolicyMembershipRequest =
  Schemas["V2CreateLeaguePolicyMembershipRequest"];
export type V2CreateEpisodeRequestRequest =
  Schemas["V2CreateEpisodeRequestRequest"];
export type V2CreateRoundRequest = Schemas["V2CreateRoundRequest"];

// ── User dashboard ─────────────────────────────────────────────────────
export type MyPolicySeason = Schemas["MyPolicySeason"];
export type MyPolicySummary = Schemas["MyPolicySummary"];
export type RecentMatchSummary = Schemas["RecentMatchSummary"];
export type MyQuickStats = Schemas["MyQuickStats"];
export type MyDashboardResponse = Schemas["MyDashboardResponse"];
export type VoRTimeSeriesPoint = Schemas["VoRTimeSeriesPoint"];
export type VoRTimeSeriesResponse = Schemas["VoRTimeSeriesResponse"];
export type LineageStat = Schemas["LineageStat"];
export type LineageStatsResponse = Schemas["LineageStatsResponse"];

// ── Bedrock Usage ──
export type BedrockUsageRow = Schemas["BedrockUsageRow"];
export type BedrockUsageResponse = Schemas["BedrockUsageResponse"];

// ── Smart Plugs (not in generated spec — routes have include_in_schema=False) ──
export type SmartPlugStatus = {
  key: string;
  label: string;
  alias?: string | null;
  online?: boolean | null;
  is_on?: boolean | null;
  apower?: number | null;
};
