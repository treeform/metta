import type { ProfileTab } from "./profile";

type SeasonTabMode = "freeplay" | "tournament";

function competitionBasePath(mode?: SeasonTabMode): string {
  return mode === "freeplay"
    ? "/observatory/freeplay"
    : "/observatory/tournament";
}

export function homeRoute() {
  return "/observatory/home";
}

export function leaderboardRoute(params?: { season?: string | null }) {
  const searchParams = new URLSearchParams();
  if (params?.season) {
    const trimmed = params.season.trim();
    if (trimmed) searchParams.set("season", trimmed);
  }
  const query = searchParams.toString();
  return query
    ? `/observatory/leaderboard?${query}`
    : "/observatory/leaderboard";
}

export function seasonLeaderboardLandingRoute(seasonName: string) {
  return `/observatory/leaderboard/${encodeURIComponent(seasonName)}`;
}

export function myPoliciesRoute() {
  return "/observatory/my-policies";
}

export function policiesRoute() {
  return "/observatory/all-policies";
}

export function policyRoute(params: {
  policyName: string;
  version?: number | null;
}): string;
export function policyRoute(policyOrParams: {
  policyName: string;
  version?: number | null;
}) {
  const encodedName = encodeURIComponent(policyOrParams.policyName);
  const identifier = policyOrParams.version
    ? `${encodedName}:v${policyOrParams.version}`
    : encodedName;
  return `/observatory/policies/${identifier}`;
}

export function policyVersionRoute(policyVersionId: string) {
  return `/observatory/policies/versions/${policyVersionId}`;
}

export function profileRoute(params?: {
  policyVersionId?: string;
  tab?: ProfileTab;
}) {
  const searchParams = new URLSearchParams();
  if (params?.policyVersionId) {
    searchParams.set("policyVersionId", params.policyVersionId);
  }
  if (params?.tab) {
    searchParams.set("tab", params.tab);
  }
  const query = searchParams.toString();
  return query ? `/observatory/profile?${query}` : "/observatory/profile";
}

export function assayRunRoute(runId: string) {
  return `/observatory/assay/${runId}`;
}

export function diagnoseRoute(runId?: string) {
  return runId
    ? `/observatory/diagnose/${encodeURIComponent(runId)}`
    : "/observatory/diagnose";
}

export function pantheonRoute() {
  return "/observatory/pantheon";
}

export function universeRoute() {
  return "/observatory/universe";
}

export function observatoryV2Route(params?: { gameOfWeek?: boolean }) {
  return params?.gameOfWeek
    ? "/observatory/v2#tab=leagues&game_of_week=1"
    : "/observatory/v2";
}

export function coworldPlayRoute() {
  return "/observatory/v2/coworld-play";
}

export function tournamentRoute(params?: { mode?: SeasonTabMode }) {
  return competitionBasePath(params?.mode);
}

export function seasonRoute(
  seasonName: string,
  params?: { mode?: SeasonTabMode },
) {
  return `${competitionBasePath(params?.mode)}/${seasonName}`;
}

export function seasonLeaderboardRoute(
  seasonName: string,
  params?: { mode?: SeasonTabMode },
) {
  const searchParams = new URLSearchParams();
  searchParams.set("view", "leaderboard");
  return `${competitionBasePath(params?.mode)}/${seasonName}?${searchParams.toString()}`;
}

export function seasonPlayersRoute(
  seasonName: string,
  params?: { stage?: string; mode?: SeasonTabMode },
) {
  const searchParams = new URLSearchParams();
  if (params?.stage) searchParams.set("stage", params.stage);
  const query = searchParams.toString();
  const base = `${competitionBasePath(params?.mode)}/${seasonName}/players`;
  return query ? `${base}?${query}` : base;
}

export function matchesRoute(
  seasonName: string,
  params: {
    stage?: string;
    pool_names?: string[];
    policy_version_ids?: string[];
    match_page?: number;
    mode?: SeasonTabMode;
  },
) {
  const searchParams = new URLSearchParams();
  if (params.stage) {
    searchParams.append("stage", params.stage);
  }
  if (params.pool_names) {
    for (const poolName of params.pool_names) {
      searchParams.append("pool_names", poolName);
    }
  }
  if (params.policy_version_ids) {
    for (const policyVersionId of params.policy_version_ids) {
      searchParams.append("policy_version_ids", policyVersionId);
    }
  }
  if (params.match_page !== undefined) {
    searchParams.append("match_page", params.match_page.toString());
  }
  const query = searchParams.toString();
  const base = `${competitionBasePath(params.mode)}/${seasonName}/matches`;
  return query ? `${base}?${query}` : base;
}

export function matchRoute(matchId: string) {
  return `/observatory/tournament/matches/${encodeURIComponent(matchId)}`;
}

export function seasonTeamsRoute(
  seasonName: string,
  params?: { mode?: SeasonTabMode },
) {
  return `${competitionBasePath(params?.mode)}/${seasonName}/teams`;
}

export function episodeRoute(episodeId: string) {
  return `/observatory/episodes/${episodeId}`;
}

export function episodeReportRoute(episodeId: string) {
  return `/observatory/episodes/${episodeId}/report`;
}

export function coworldReplayRoute(coworldId: string, replayUri: string) {
  return `/observatory/coworld-replays/${encodeURIComponent(coworldId)}?replay_uri=${encodeURIComponent(replayUri)}`;
}

export function episodeJobsRoute(params?: { jobId?: string }) {
  if (params?.jobId) return `/observatory/episode-jobs?jobId=${params.jobId}`;
  return "/observatory/episode-jobs";
}

export function trainBoardRoute() {
  return "/observatory/train-board";
}

export function chatpropRoute() {
  return "/observatory/chatprop";
}

export function adminUsersRoute() {
  return "/observatory/admin/users";
}

export function adminUserRoute(userId: string) {
  return `/observatory/admin/users/${encodeURIComponent(userId)}`;
}

export function bardoRoute() {
  return "/observatory/bardo";
}

export function sqlQueryRoute() {
  return "/observatory/sql-query";
}

export function smartPlugsRoute() {
  return "/observatory/infra/smart-plugs";
}

export function bedrockUsageRoute() {
  return "/observatory/admin/bedrock-usage";
}

export function credentialsRoute() {
  return "/observatory/credentials";
}

export function authLoginRoute() {
  return "/observatory/auth/login";
}

export function myDashboardRoute() {
  return "/observatory/me";
}

export function policyOverviewRoute(policyId: string) {
  return `/observatory/policies/${policyId}/overview`;
}

export function userRoute(userId: string) {
  return `/observatory/users/${encodeURIComponent(userId)}`;
}
