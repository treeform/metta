import { notFound, redirect } from "next/navigation";

import type {
  AdminUserDetailResponse,
  AdminUserPolicyRow,
  AdminUserReportRow,
  AdminUsersReportResponse,
  AIQueryResponse,
  BedrockUsageResponse,
  BedrockUsageRow,
  AssayResultsResponse,
  AssayRunResponse,
  EpisodeQueryRequest,
  EpisodeQueryResponse,
  EpisodeStatsResponse,
  FreeplayResultEntry,
  JobRequest,
  JobStatus,
  LeaderboardEntry,
  MembershipHistoryEntry,
  MyDashboardResponse,
  MyHomeSummary,
  PoliciesResponse,
  PlayerCredentialCreateResponse,
  PlayerCredentialResponseBase,
  PlayerResponse,
  PolicyRanking,
  PolicySummary,
  PolicyVersionScore,
  PolicyVersionRow,
  PolicyVersionsResponse,
  ProgressResponse,
  ScorePoliciesLeaderboardEntry,
  SeasonDetail,
  SeasonLeaderboardQuery,
  SeasonMatchSummary,
  SeasonSummary,
  SeasonTeamsQuery,
  SeasonVersionInfo,
  CredentialCreateResponse,
  CredentialResponseBase,
  SmartPlugStatus,
  SQLQueryRequest,
  SQLQueryResponse,
  StageLeaderboardQuery,
  StageLeaderboardType,
  StageStats,
  SubmissionResponse,
  TableInfo,
  TableSchema,
  TeamSummary,
  TopPerformingPoliciesBySeasonEntry,
  VoRTimeSeriesResponse,
  LineageStatsResponse,
} from "@observatory/lib/api";
import { isOutageSimulated } from "@observatory/lib/debug/simulate-outage";
import { homeRoute } from "@observatory/lib/routes";

// Re-export generated API types so existing `import { X } from '@/lib/repo'`
// statements continue to work.
export type {
  AdminUserDetailResponse,
  AdminUserPolicyRow,
  AdminUserPolicySeason,
  AdminUserReportRow,
  AdminUsersReportResponse,
  AgentStatsDetail,
  AIQueryRequest,
  AIQueryResponse,
  BedrockUsageResponse,
  BedrockUsageRow,
  EpisodePolicyStat,
  EpisodeQueryRequest,
  EpisodeQueryResponse,
  EpisodeStatsResponse,
  EpisodeWithTags,
  FreeplayResultEntry,
  JobEpisodeInfo,
  JobMatchInfo,
  JobPolicyVersionSummary,
  JobRequest,
  JobStatus,
  LeaderboardEntry,
  MembershipHistoryEntry,
  MyDashboardResponse,
  MyHomeSummary,
  MyPolicySeason,
  MyPolicySummary,
  MyQuickStats,
  PoliciesResponse,
  PlayerCredentialCreateResponse,
  PlayerCredentialResponseBase,
  PlayerResponse,
  PolicyRanking,
  PolicyRow,
  PolicyStatsDetail,
  PolicySummary,
  PolicyVersionRow,
  PolicyVersionsResponse,
  PolicyVersionScore,
  PolicyVersionSummary,
  PoolInfo,
  PoolMembership,
  ProgressResponse,
  RecentMatchSummary,
  ScorePoliciesLeaderboardEntry,
  SeasonDetail,
  SeasonLeaderboardQuery,
  SeasonMatchPlayerSummary,
  SeasonMatchSummary,
  SeasonSummary,
  SeasonTeamsQuery,
  SeasonVersionInfo,
  CredentialCreateResponse,
  CredentialResponseBase,
  SmartPlugStatus,
  SQLQueryRequest,
  SQLQueryResponse,
  StageLeaderboardQuery,
  StageLeaderboardType,
  StageStats,
  SubmissionResponse,
  TableInfo,
  TableSchema,
  TeamCogSummary,
  TeamSummary,
  TopPerformingPoliciesBySeasonEntry,
  UserRow,
  VoRTimeSeriesResponse,
  LineageStatsResponse,
} from "@observatory/lib/api";

export type AdminUserSubmittedPolicy = AdminUserPolicyRow;

// ── Frontend-only types (not from the API spec) ─────────────────────────

// ApiError carries a `transient` flag to distinguish recoverable outages from
// permanent errors. The message is prefixed with "__transient__" so the flag
// survives Next.js SSR error serialisation (which strips custom properties).
export class ApiError extends Error {
  transient: boolean;
  constructor(message: string, transient: boolean) {
    // Prefix message so the classification survives Next.js SSR serialisation,
    // which strips all custom properties and preserves only `message`/`digest`.
    super(transient ? `__transient__${message}` : `__permanent__${message}`);
    this.transient = transient;
    this.name = "ApiError";
  }
}

const decodePathSegment = (value: string) => {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
};

const encodePathSegment = (value: string) =>
  encodeURIComponent(decodePathSegment(value));

export type MatchStatus =
  | "pending"
  | "scheduled"
  | "running"
  | "completed"
  | "failed";

export const ALL_JOB_STATUSES = [
  "pending",
  "dispatched",
  "running",
  "completed",
  "failed",
] as const;

export type RequestLogEntry = {
  id: string;
  endpoint: string;
  method: string;
  durationMs: number;
  status: number;
  error?: string;
  source: "server" | "client";
  timestamp: number;
};

export type OnRequestCallback = (entry: RequestLogEntry) => void;

let nextRequestId = 0;
const MAX_MATCH_POLICY_VERSION_IDS_PER_REQUEST = 100;
const TRANSIENT_OUTAGE_MESSAGE =
  "Observatory is temporarily unreachable — please try again in a moment.";
const BAD_GATEWAY_FALLBACK_MESSAGE =
  "Observatory API is temporarily unavailable.";
const MAX_BAD_GATEWAY_MESSAGE_LENGTH = 500;

function extractBadGatewayMessage(bodyMessage: string | undefined): string {
  const trimmed = bodyMessage?.trim();
  let candidateMessage = trimmed;
  if (trimmed && trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed);
      const fromJson =
        typeof (parsed as any)?.error === "string"
          ? (parsed as any).error
          : typeof (parsed as any)?.detail === "string"
            ? (parsed as any).detail
            : undefined;
      if (fromJson) {
        candidateMessage = fromJson.trim();
      }
    } catch {
      // ignore JSON parse errors
    }
  }
  const looksLikeHtml = candidateMessage?.includes("<");
  const isTooLong =
    (candidateMessage?.length ?? 0) > MAX_BAD_GATEWAY_MESSAGE_LENGTH;
  return candidateMessage && !looksLikeHtml && !isTooLong
    ? candidateMessage
    : BAD_GATEWAY_FALLBACK_MESSAGE;
}

export class Repo {
  constructor(
    public baseUrl: string = "http://localhost:8000",
    private authHeaders: Record<string, string> | null = null,
    private onRequest?: OnRequestCallback,
    private actAsExternal: boolean = false,
  ) {}

  private getHeaders(contentType?: string): Record<string, string> {
    const headers: Record<string, string> = { ...this.authHeaders };

    if (contentType) {
      headers["Content-Type"] = contentType;
    }

    if (this.actAsExternal) {
      headers["X-Act-As-External"] = "true";
    }

    return headers;
  }

  private logRequest(
    endpoint: string,
    method: string,
    startTime: number,
    status: number,
    error?: string,
  ) {
    if (!this.onRequest) return;
    this.onRequest({
      id: `req-${nextRequestId++}-${Date.now()}`,
      endpoint,
      method,
      durationMs: Math.round(performance.now() - startTime),
      status,
      error,
      source: typeof window === "undefined" ? "server" : "client",
      timestamp: Date.now(),
    });
  }

  private throwIfOutage(endpoint: string, method: string): void {
    if (!isOutageSimulated()) return;
    const startTime = performance.now();
    this.logRequest(endpoint, method, startTime, 0, "Simulated API outage");
    throw new ApiError("Simulated API outage", true);
  }

  private rethrowFetchError(
    endpoint: string,
    method: string,
    startTime: number,
    err: unknown,
  ): never {
    const message = err instanceof Error ? err.message : String(err);
    this.logRequest(endpoint, method, startTime, 0, message);
    if (err instanceof TypeError) {
      throw new ApiError(TRANSIENT_OUTAGE_MESSAGE, true);
    }
    throw err;
  }

  private async handleErrorResponse(response: Response): Promise<never> {
    if (response.status === 401) {
      if (typeof window === "undefined") {
        redirect(homeRoute());
      } else {
        window.location.href = homeRoute();
        throw new Error("Session expired, redirecting to login...");
      }
    }
    if (response.status === 404) {
      if (typeof window === "undefined") {
        notFound();
      }
      throw new ApiError("Not found", false);
    }
    if (response.status === 502) {
      let bodyMessage: string | undefined;
      try {
        bodyMessage = await response.text();
      } catch {
        // ignore
      }
      throw new ApiError(extractBadGatewayMessage(bodyMessage), true);
    }
    if (response.status === 429) {
      throw new ApiError("Too many requests — please try again soon.", true);
    }
    if (response.status === 503) {
      throw new ApiError(
        "Service temporarily unavailable — please try again",
        true,
      );
    }
    if (
      response.status === 504 ||
      response.status === 522 ||
      response.status === 524
    ) {
      throw new ApiError(TRANSIENT_OUTAGE_MESSAGE, true);
    }
    let detail: string | undefined;
    try {
      const body = await response.json();
      detail = body.detail;
    } catch {
      // Ignore JSON parse errors
    }
    throw new ApiError(
      detail
        ? JSON.stringify(detail, null, 2)
        : `API call failed: ${response.status} ${response.statusText}`,
      false,
    );
  }

  private async apiCall<T>(endpoint: string): Promise<T> {
    this.throwIfOutage(endpoint, "GET");
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        headers: this.getHeaders(),
        cache: "no-store",
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "GET", startTime, err);
    }
    this.logRequest(
      endpoint,
      "GET",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.json();
  }

  private async apiCallWithBody<T>(endpoint: string, body: any): Promise<T> {
    this.throwIfOutage(endpoint, "POST");
    const serializedBody = JSON.stringify(body);
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        method: "POST",
        headers: this.getHeaders("application/json"),
        body: serializedBody,
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "POST", startTime, err);
    }
    this.logRequest(
      endpoint,
      "POST",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.json();
  }

  private async apiCallText(endpoint: string): Promise<string> {
    this.throwIfOutage(endpoint, "GET");
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        headers: this.getHeaders(),
        cache: "no-store",
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "GET", startTime, err);
    }
    this.logRequest(
      endpoint,
      "GET",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.text();
  }

  private async apiCallDelete(endpoint: string): Promise<void> {
    this.throwIfOutage(endpoint, "DELETE");
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        method: "DELETE",
        headers: this.getHeaders(),
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "DELETE", startTime, err);
    }
    this.logRequest(
      endpoint,
      "DELETE",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
  }

  // User credential methods
  async listUserCredentials(): Promise<CredentialResponseBase[]> {
    return this.apiCall<CredentialResponseBase[]>("/credentials");
  }

  async createUserCredential(
    name: string,
    scopes: string[] = ["write"],
  ): Promise<CredentialCreateResponse> {
    return this.apiCallWithBody<CredentialCreateResponse>("/credentials", {
      name,
      scopes,
    });
  }

  async deleteUserCredential(id: string): Promise<void> {
    return this.apiCallDelete(`/credentials/${id}`);
  }

  async listPlayers(): Promise<PlayerResponse[]> {
    return this.apiCall<PlayerResponse[]>("/players");
  }

  async createPlayer(name: string): Promise<PlayerResponse> {
    return this.apiCallWithBody<PlayerResponse>("/players", { name });
  }

  async listPlayerCredentials(
    playerId: string,
  ): Promise<PlayerCredentialResponseBase[]> {
    return this.apiCall<PlayerCredentialResponseBase[]>(
      `/players/${encodePathSegment(playerId)}/credentials`,
    );
  }

  async createPlayerCredential(
    playerId: string,
    name: string,
  ): Promise<PlayerCredentialCreateResponse> {
    return this.apiCallWithBody<PlayerCredentialCreateResponse>(
      `/players/${encodePathSegment(playerId)}/credentials`,
      { name },
    );
  }

  async deletePlayerCredential(
    playerId: string,
    credentialId: string,
  ): Promise<void> {
    return this.apiCallDelete(
      `/players/${encodePathSegment(playerId)}/credentials/${encodePathSegment(credentialId)}`,
    );
  }

  async uploadPlayerAvatar(
    playerId: string,
    file: File,
  ): Promise<{ avatar_url: string }> {
    const endpoint = `/players/${encodePathSegment(playerId)}/avatar`;
    this.throwIfOutage(endpoint, "POST");
    const form = new FormData();
    form.append("file", file);
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        method: "POST",
        headers: this.getHeaders(),
        body: form,
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "POST", startTime, err);
    }
    this.logRequest(
      endpoint,
      "POST",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.json();
  }

  async deletePlayerAvatar(playerId: string): Promise<void> {
    return this.apiCallDelete(`/players/${encodePathSegment(playerId)}/avatar`);
  }

  // User methods
  async whoami(): Promise<{
    user_email: string;
    is_softmax_team_member: boolean;
    is_softmax_admin: boolean;
    subject_type: string;
    owner_user_id: string | null;
    subject_id: string | null;
    scopes: string[];
  }> {
    return this.apiCall<{
      user_email: string;
      is_softmax_team_member: boolean;
      is_softmax_admin: boolean;
      subject_type: string;
      owner_user_id: string | null;
      subject_id: string | null;
      scopes: string[];
    }>("/whoami");
  }

  async getAdminUsersReport(): Promise<AdminUsersReportResponse> {
    return this.apiCall<AdminUsersReportResponse>("/admin/users");
  }

  async getAdminUser(userId: string): Promise<AdminUserDetailResponse> {
    return this.apiCall<AdminUserDetailResponse>(
      `/admin/users/${encodePathSegment(userId)}`,
    );
  }

  async getSmartPlugStatus(): Promise<{
    refreshed_at: string;
    items: SmartPlugStatus[];
  }> {
    return this.apiCall<{ refreshed_at: string; items: SmartPlugStatus[] }>(
      "/infra/smart-plugs/status",
    );
  }

  async setSmartPlugPower(request: {
    key: string;
    on: boolean;
    toggle_after?: number | null;
  }): Promise<void> {
    await this.apiCallWithBody<unknown>("/infra/smart-plugs/power", request);
  }

  async getBedrockUsage(period: string): Promise<BedrockUsageResponse> {
    return this.apiCall<BedrockUsageResponse>(
      `/admin/bedrock-usage?period=${encodeURIComponent(period)}`,
    );
  }

  // SQL query methods
  async listTables(): Promise<TableInfo[]> {
    return this.apiCall<TableInfo[]>("/sql/tables");
  }

  async getTableSchema(tableName: string): Promise<TableSchema> {
    return this.apiCall<TableSchema>(
      `/sql/tables/${encodeURIComponent(tableName)}/schema`,
    );
  }

  async executeQuery(request: SQLQueryRequest): Promise<SQLQueryResponse> {
    return this.apiCallWithBody<SQLQueryResponse>("/sql/query", request);
  }

  async generateAIQuery(description: string): Promise<AIQueryResponse> {
    return this.apiCallWithBody<AIQueryResponse>("/sql/generate-query", {
      description,
    });
  }

  // Policy methods
  async getPolicyVersion(policyVersionId: string): Promise<PolicyVersionRow> {
    return this.apiCall<PolicyVersionRow>(
      `/stats/policy-versions/${policyVersionId}`,
    );
  }

  async getPolicyVersionsBatch(
    policyVersionIds: string[],
  ): Promise<PolicyVersionRow[]> {
    const chunkSize = 10;
    const results: PolicyVersionRow[] = [];

    for (let i = 0; i < policyVersionIds.length; i += chunkSize) {
      const chunk = policyVersionIds.slice(i, i + chunkSize);
      const params = chunk.map((id) => `policy_version_ids=${id}`).join("&");
      const response = await this.apiCall<PolicyVersionsResponse>(
        `/stats/policy-versions?${params}&limit=${chunk.length}`,
      );
      results.push(...response.entries);
    }

    return results;
  }

  async queryEpisodes(
    request: EpisodeQueryRequest,
  ): Promise<EpisodeQueryResponse> {
    return this.apiCallWithBody<EpisodeQueryResponse>(
      "/stats/episodes/query",
      request,
    );
  }

  async getPolicies(params?: {
    name_exact?: string;
    name_fuzzy?: string;
    mine?: boolean;
    limit?: number;
    offset?: number;
    sort?: "created_at" | "latest_version_created_at";
  }): Promise<PoliciesResponse> {
    const searchParams = new URLSearchParams();
    if (params?.name_exact)
      searchParams.append("name_exact", params.name_exact);
    if (params?.name_fuzzy)
      searchParams.append("name_fuzzy", params.name_fuzzy);
    if (params?.mine) searchParams.append("mine", "true");
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    if (params?.sort) searchParams.append("sort", params.sort);
    const query = searchParams.toString();
    return this.apiCall<PoliciesResponse>(
      `/stats/policies${query ? `?${query}` : ""}`,
    );
  }

  async getPolicyVersions(params?: {
    name_exact?: string;
    name_fuzzy?: string;
    mine?: boolean;
    player_id?: string;
    include_unbound_player?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<PolicyVersionsResponse> {
    const searchParams = new URLSearchParams();
    if (params?.name_exact)
      searchParams.append("name_exact", params.name_exact);
    if (params?.name_fuzzy)
      searchParams.append("name_fuzzy", params.name_fuzzy);
    if (params?.mine) searchParams.append("mine", "true");
    if (params?.player_id) searchParams.append("player_id", params.player_id);
    if (params?.include_unbound_player)
      searchParams.append("include_unbound_player", "true");
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    const query = searchParams.toString();
    return this.apiCall<PolicyVersionsResponse>(
      `/stats/policy-versions${query ? `?${query}` : ""}`,
    );
  }

  async searchPolicyVersions(params?: {
    q?: string;
    mine?: boolean;
    player_id?: string;
    include_unbound_player?: boolean;
    limit?: number;
    offset?: number;
    latest_per_policy?: boolean;
  }): Promise<PolicyVersionsResponse> {
    const searchParams = new URLSearchParams();
    if (params?.q !== undefined) searchParams.append("q", params.q);
    if (params?.mine) searchParams.append("mine", "true");
    if (params?.player_id) searchParams.append("player_id", params.player_id);
    if (params?.include_unbound_player)
      searchParams.append("include_unbound_player", "true");
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    if (params?.latest_per_policy !== undefined)
      searchParams.append(
        "latest_per_policy",
        params.latest_per_policy ? "true" : "false",
      );
    const query = searchParams.toString();
    return this.apiCall<PolicyVersionsResponse>(
      `/stats/policy-search${query ? `?${query}` : ""}`,
    );
  }

  async getVersionsForPolicy(
    policyId: string,
    params?: {
      limit?: number;
      offset?: number;
      mine?: boolean;
      player_id?: string;
      include_unbound_player?: boolean;
    },
  ): Promise<PolicyVersionsResponse> {
    const searchParams = new URLSearchParams();
    searchParams.append("policy_id", policyId);
    if (params?.mine) searchParams.append("mine", "true");
    if (params?.player_id) searchParams.append("player_id", params.player_id);
    if (params?.include_unbound_player)
      searchParams.append("include_unbound_player", "true");
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    return this.apiCall<PolicyVersionsResponse>(
      `/stats/policy-versions?${searchParams}`,
    );
  }

  async getJobs(params?: {
    job_type?: string;
    statuses?: JobStatus[];
    job_id?: string;
    policy_version_id?: string;
    season_id?: string;
    pool_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<JobRequest[]> {
    const searchParams = new URLSearchParams();
    if (params?.job_type) searchParams.append("job_type", params.job_type);
    if (params?.job_id) searchParams.append("job_id", params.job_id);
    if (params?.policy_version_id)
      searchParams.append("policy_version_id", params.policy_version_id);
    if (params?.season_id) searchParams.append("season_id", params.season_id);
    if (params?.pool_id) searchParams.append("pool_id", params.pool_id);
    if (params?.statuses) {
      for (const status of params.statuses) {
        searchParams.append("statuses", status);
      }
    }
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    const query = searchParams.toString();
    return this.apiCall<JobRequest[]>(`/jobs${query ? `?${query}` : ""}`);
  }

  async getJobArtifact(jobId: string, artifactType: string): Promise<string> {
    const endpoint = `/jobs/${jobId}/artifacts/${artifactType}`;
    this.throwIfOutage(endpoint, "GET");
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        headers: this.getHeaders(),
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "GET", startTime, err);
    }
    this.logRequest(
      endpoint,
      "GET",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.text();
  }

  async getJobEpisodeStats(jobId: string): Promise<EpisodeStatsResponse> {
    return this.apiCall<EpisodeStatsResponse>(`/jobs/${jobId}/episode-stats`);
  }

  // Policy logs use a separate endpoint from getJobArtifact because they require an
  // agent index parameter. See job_artifacts.py for backend unification notes.
  async listJobPolicyLogs(jobId: string): Promise<string[]> {
    return this.apiCall<string[]>(`/jobs/${jobId}/policy-logs`);
  }

  async getJobPolicyLogContent(
    jobId: string,
    agentIdx: number,
  ): Promise<string> {
    const endpoint = `/jobs/${jobId}/policy-logs/${agentIdx}`;
    this.throwIfOutage(endpoint, "GET");
    const startTime = performance.now();
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        headers: this.getHeaders(),
      });
    } catch (err: unknown) {
      this.rethrowFetchError(endpoint, "GET", startTime, err);
    }
    this.logRequest(
      endpoint,
      "GET",
      startTime,
      response.status,
      response.ok ? undefined : `${response.status}`,
    );
    if (!response.ok) {
      await this.handleErrorResponse(response);
    }
    return response.text();
  }

  // Tournament methods
  async getSeasons(): Promise<SeasonSummary[]> {
    return this.apiCall<SeasonSummary[]>("/tournament/seasons");
  }

  async getSeason(seasonName: string): Promise<SeasonDetail> {
    return this.apiCall<SeasonDetail>(
      `/tournament/seasons/${encodePathSegment(seasonName)}`,
    );
  }

  async getSeasonVersions(seasonName: string): Promise<SeasonVersionInfo[]> {
    return this.apiCall<SeasonVersionInfo[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/versions`,
    );
  }

  async getSeasonLeaderboard(
    seasonName: string,
    params?: SeasonLeaderboardQuery,
  ): Promise<LeaderboardEntry[]> {
    const searchParams = new URLSearchParams();
    if (params?.pool) searchParams.append("pool", params.pool);
    const query = searchParams.toString();
    return this.apiCall<LeaderboardEntry[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/leaderboard${query ? `?${query}` : ""}`,
    );
  }

  async getFreeplayResults(
    seasonName: string,
    params?: { search?: string; all_versions?: boolean },
  ): Promise<FreeplayResultEntry[]> {
    const searchParams = new URLSearchParams();
    if (params?.search) searchParams.append("search", params.search);
    if (params?.all_versions) searchParams.append("all_versions", "true");
    const query = searchParams.toString();
    return this.apiCall<FreeplayResultEntry[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/freeplay-results${query ? `?${query}` : ""}`,
    );
  }

  async getSeasonStageLeaderboard(
    seasonName: string,
    leaderboardType: "policy",
    poolName: string,
    params?: StageLeaderboardQuery,
  ): Promise<LeaderboardEntry[]>;
  async getSeasonStageLeaderboard(
    seasonName: string,
    leaderboardType: "team",
    poolName: string,
    params?: StageLeaderboardQuery,
  ): Promise<TeamSummary[]>;
  async getSeasonStageLeaderboard(
    seasonName: string,
    leaderboardType: "score-policies",
    poolName: string,
    params?: StageLeaderboardQuery,
  ): Promise<ScorePoliciesLeaderboardEntry[]>;
  async getSeasonStageLeaderboard(
    seasonName: string,
    leaderboardType: StageLeaderboardType,
    poolName: string,
    params?: StageLeaderboardQuery,
  ): Promise<
    LeaderboardEntry[] | TeamSummary[] | ScorePoliciesLeaderboardEntry[]
  > {
    const query = "";
    return this.apiCall<
      LeaderboardEntry[] | TeamSummary[] | ScorePoliciesLeaderboardEntry[]
    >(
      `/tournament/seasons/${encodePathSegment(seasonName)}/leaderboard/${encodePathSegment(leaderboardType)}/${encodePathSegment(poolName)}${query ? `?${query}` : ""}`,
    );
  }

  async getSeasonPolicies(
    seasonName: string,
    params?: { mine?: boolean },
  ): Promise<PolicySummary[]> {
    const searchParams = new URLSearchParams();
    if (params?.mine) searchParams.append("mine", "true");
    const query = searchParams.toString();
    return this.apiCall<PolicySummary[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/policies${query ? `?${query}` : ""}`,
    );
  }

  async getSeasonMatches(
    seasonName: string,
    params?: {
      limit?: number;
      offset?: number;
      pool_names?: string[];
      policy_version_ids?: string[];
    },
  ): Promise<SeasonMatchSummary[]> {
    const policyVersionIds = params?.policy_version_ids;
    if (
      policyVersionIds &&
      policyVersionIds.length > MAX_MATCH_POLICY_VERSION_IDS_PER_REQUEST
    ) {
      const requestedLimit = params.limit ?? 50;
      const requestedOffset = params.offset ?? 0;
      const requests: Promise<SeasonMatchSummary[]>[] = [];
      for (
        let start = 0;
        start < policyVersionIds.length;
        start += MAX_MATCH_POLICY_VERSION_IDS_PER_REQUEST
      ) {
        requests.push(
          this.getSeasonMatches(seasonName, {
            ...params,
            limit: requestedLimit + requestedOffset,
            offset: 0,
            policy_version_ids: policyVersionIds.slice(
              start,
              start + MAX_MATCH_POLICY_VERSION_IDS_PER_REQUEST,
            ),
          }),
        );
      }

      const matches = [
        ...new Map(
          (await Promise.all(requests))
            .flat()
            .map((match) => [match.id, match] as const),
        ).values(),
      ].sort(
        (left, right) =>
          right.created_at.localeCompare(left.created_at) ||
          right.id.localeCompare(left.id),
      );
      return matches.slice(requestedOffset, requestedOffset + requestedLimit);
    }

    const searchParams = new URLSearchParams();
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    if (params?.pool_names) {
      for (const name of params.pool_names) {
        searchParams.append("pool_names", name);
      }
    }
    if (params?.policy_version_ids) {
      for (const id of params.policy_version_ids) {
        searchParams.append("policy_version_ids", id);
      }
    }
    const query = searchParams.toString();
    return this.apiCall<SeasonMatchSummary[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/matches${query ? `?${query}` : ""}`,
    );
  }

  async getMatch(matchId: string): Promise<SeasonMatchSummary> {
    return this.apiCall<SeasonMatchSummary>(
      `/tournament/matches/${encodeURIComponent(matchId)}`,
    );
  }

  async getMatchArtifact(
    matchId: string,
    policyVersionId: string,
    artifactType: "logs" | "error-info",
  ): Promise<string> {
    return this.apiCallText(
      `/tournament/matches/${encodeURIComponent(matchId)}/${encodeURIComponent(policyVersionId)}/artifacts/${artifactType}`,
    );
  }

  async submitToSeason(
    seasonName: string,
    policyVersionId: string,
  ): Promise<SubmissionResponse> {
    return this.apiCallWithBody<SubmissionResponse>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/submissions`,
      { policy_version_id: policyVersionId },
    );
  }

  async getPolicyMemberships(
    policyVersionId: string,
  ): Promise<MembershipHistoryEntry[]> {
    return this.apiCall<MembershipHistoryEntry[]>(
      `/tournament/policies/${encodeURIComponent(policyVersionId)}/memberships`,
    );
  }

  async getMyMemberships(): Promise<Record<string, string[]>> {
    return this.apiCall<Record<string, string[]>>("/tournament/my-memberships");
  }

  async getTopPerformingPoliciesBySeason(params?: {
    policy_limit?: number;
  }): Promise<TopPerformingPoliciesBySeasonEntry[]> {
    const searchParams = new URLSearchParams();
    if (params?.policy_limit !== undefined) {
      searchParams.append("policy_limit", params.policy_limit.toString());
    }
    const query = searchParams.toString();
    return this.apiCall<TopPerformingPoliciesBySeasonEntry[]>(
      `/tournament/top-performing-policies-by-season${query ? `?${query}` : ""}`,
    );
  }

  async getMyHomeSummary(): Promise<MyHomeSummary> {
    return this.apiCall<MyHomeSummary>("/tournament/my-home-summary");
  }

  async getMyVoRTimeSeries(
    seasonName?: string | null,
    params?: { limit?: number },
  ): Promise<VoRTimeSeriesResponse> {
    const searchParams = new URLSearchParams();
    if (seasonName) searchParams.append("season_name", seasonName);
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    const query = searchParams.toString();
    return this.apiCall<VoRTimeSeriesResponse>(
      `/tournament/my-vor-time-series${query ? `?${query}` : ""}`,
    );
  }

  async getMyLineageStats(
    seasonName?: string | null,
  ): Promise<LineageStatsResponse> {
    const searchParams = new URLSearchParams();
    if (seasonName) searchParams.append("season_name", seasonName);
    const query = searchParams.toString();
    return this.apiCall<LineageStatsResponse>(
      `/tournament/my-lineage-stats${query ? `?${query}` : ""}`,
    );
  }

  async getSeasonProgress(seasonName: string): Promise<ProgressResponse> {
    return this.apiCall<ProgressResponse>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/progress`,
    );
  }

  async startSeason(seasonName: string): Promise<ProgressResponse> {
    return this.apiCallWithBody<ProgressResponse>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/start`,
      {},
    );
  }

  async retirePolicyFromSeason(
    seasonName: string,
    policyVersionId: string,
    notes?: string,
  ): Promise<{ policy_version_id: string; pools_retired: string[] }> {
    return this.apiCallWithBody<{
      policy_version_id: string;
      pools_retired: string[];
    }>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/policies/${encodePathSegment(policyVersionId)}/retire`,
      { notes: notes ?? null },
    );
  }

  async getAvailableCompatVersions(): Promise<string[]> {
    return this.apiCall<string[]>("/tournament/compat-versions");
  }

  async rollSeason(
    seasonId: string,
    compatVersion: string,
  ): Promise<SeasonSummary> {
    return this.apiCallWithBody<SeasonSummary>(
      `/tournament/seasons/${encodePathSegment(seasonId)}/roll`,
      {
        compat_version: compatVersion,
      },
    );
  }

  async updateCurrentSeasonCompatVersion(
    seasonId: string,
    compatVersion: string,
  ): Promise<SeasonSummary> {
    return this.apiCallWithBody<SeasonSummary>(
      `/tournament/seasons/${encodePathSegment(seasonId)}/update-current-season-compat-version`,
      { compat_version: compatVersion },
    );
  }

  async getCurrentSeasonVisibility(
    seasonId: string,
  ): Promise<{ public: boolean; hidden: boolean }> {
    return this.apiCall<{ public: boolean; hidden: boolean }>(
      `/tournament/seasons/${encodePathSegment(seasonId)}/current-season-visibility`,
    );
  }

  async updateCurrentSeasonVisibility(
    seasonId: string,
    visibility: { public: boolean; hidden: boolean },
  ): Promise<{ public: boolean; hidden: boolean }> {
    return this.apiCallWithBody<{ public: boolean; hidden: boolean }>(
      `/tournament/seasons/${encodePathSegment(seasonId)}/update-current-season-visibility`,
      visibility,
    );
  }

  async getSeasonStages(seasonName: string): Promise<StageStats[]> {
    return this.apiCall<StageStats[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/stages`,
    );
  }

  async getSeasonTeams(
    seasonName: string,
    params?: SeasonTeamsQuery,
  ): Promise<TeamSummary[]> {
    const searchParams = new URLSearchParams();
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    if (params?.pool_name) searchParams.append("pool_name", params.pool_name);
    if (params?.eliminated !== undefined && params.eliminated !== null) {
      searchParams.append("eliminated", params.eliminated.toString());
    }
    if (params?.policy_version_id)
      searchParams.append("policy_version_id", params.policy_version_id);
    const query = searchParams.toString();
    return this.apiCall<TeamSummary[]>(
      `/tournament/seasons/${encodePathSegment(seasonName)}/teams${query ? `?${query}` : ""}`,
    );
  }

  // ── Assay ──────────────────────────────────────────────────────────────

  async getAssayRuns(policyVersionId: string): Promise<AssayRunResponse[]> {
    const query = new URLSearchParams({ policy_version_id: policyVersionId });
    return this.apiCall<AssayRunResponse[]>(`/assay/runs?${query}`);
  }

  async getAssayRun(runId: string): Promise<AssayRunResponse> {
    return this.apiCall<AssayRunResponse>(
      `/assay/runs/${encodeURIComponent(runId)}`,
    );
  }

  async cancelAssayRun(runId: string): Promise<AssayRunResponse> {
    return this.apiCallWithBody<AssayRunResponse>(
      `/assay/runs/${encodeURIComponent(runId)}/cancel`,
      {},
    );
  }

  async submitAssayRun(
    policyVersionId: string,
    missionSet: string = "cvc_evals",
  ): Promise<AssayRunResponse> {
    return this.apiCallWithBody<AssayRunResponse>("/assay/runs/submit", {
      policy_version_id: policyVersionId,
      mission_set: missionSet,
    });
  }

  async getAssayResults(runId: string): Promise<AssayResultsResponse> {
    return this.apiCall<AssayResultsResponse>(
      `/assay/runs/${encodeURIComponent(runId)}/results`,
    );
  }

  // ── User / lineage endpoints ──────────────────────────────────────────

  async getMyDashboard(): Promise<MyDashboardResponse> {
    return this.apiCall<MyDashboardResponse>("/tournament/my-dashboard");
  }

  async getPolicyRankings(policyVersionId: string): Promise<PolicyRanking[]> {
    return this.apiCall<PolicyRanking[]>(
      `/tournament/policies/${encodePathSegment(policyVersionId)}/rankings`,
    );
  }

  async getCrossSeasonMatches(
    policyVersionId: string,
    params?: { limit?: number; offset?: number },
  ): Promise<SeasonMatchSummary[]> {
    const searchParams = new URLSearchParams();
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    const query = searchParams.toString();
    return this.apiCall<SeasonMatchSummary[]>(
      `/tournament/policies/${encodePathSegment(policyVersionId)}/cross-season-matches${query ? `?${query}` : ""}`,
    );
  }

  async getPlayerProfile(userId: string): Promise<MyDashboardResponse> {
    return this.apiCall<MyDashboardResponse>(
      `/tournament/users/${encodePathSegment(userId)}`,
    );
  }

  async getPolicyVersionScores(
    policyId: string,
    params?: { limit?: number; offset?: number },
  ): Promise<PolicyVersionScore[]> {
    const searchParams = new URLSearchParams();
    if (params?.limit !== undefined)
      searchParams.append("limit", params.limit.toString());
    if (params?.offset !== undefined)
      searchParams.append("offset", params.offset.toString());
    const query = searchParams.toString();
    return this.apiCall<PolicyVersionScore[]>(
      `/tournament/lineages/${encodePathSegment(policyId)}/version-scores${query ? `?${query}` : ""}`,
    );
  }

  async getLineageVersionMemberships(
    policyId: string,
  ): Promise<Record<string, string[]>> {
    return this.apiCall<Record<string, string[]>>(
      `/tournament/lineages/${encodePathSegment(policyId)}/version-memberships`,
    );
  }
}
