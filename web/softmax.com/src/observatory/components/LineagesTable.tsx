"use client";

import { useMemo, useState } from "react";
import { computeChips } from "@observatory/lib/chips";
import { PolicyChips } from "@observatory/components/PolicyChip";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type {
  MyPolicySeason,
  MyPolicySummary,
  RecentMatchSummary,
  SeasonMatchSummary,
} from "@observatory/lib/api";
import {
  policyOverviewRoute,
  policyRoute,
  seasonRoute,
} from "@observatory/lib/routes";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";

function findBestRankedSeason(
  seasons: MyPolicySeason[],
): MyPolicySeason | null {
  let best: MyPolicySeason | null = null;
  for (const s of seasons) {
    if (
      s.rank != null &&
      (best == null || best.rank == null || s.rank < best.rank)
    ) {
      best = s;
    }
  }
  return best;
}

function findBestVersion(
  policyName: string,
  allMatches: SeasonMatchSummary[],
): { version: number; avgScore: number } | null {
  const versionScores = new Map<number, number[]>();
  for (const m of allMatches) {
    if (m.status !== "completed") continue;
    for (const p of m.players) {
      if (
        p.policy.name === policyName &&
        p.policy.version != null &&
        p.score != null
      ) {
        const scores = versionScores.get(p.policy.version) ?? [];
        scores.push(p.score);
        versionScores.set(p.policy.version, scores);
      }
    }
  }
  let best: { version: number; avgScore: number } | null = null;
  for (const [version, scores] of versionScores) {
    const avg = scores.reduce((s, v) => s + v, 0) / scores.length;
    if (best == null || avg > best.avgScore) {
      best = { version, avgScore: avg };
    }
  }
  return best;
}

function isPlaying(
  policyName: string,
  allMatches: SeasonMatchSummary[],
): boolean {
  const hourAgo = Date.now() - 60 * 60 * 1000;
  return allMatches.some(
    (m) =>
      new Date(m.created_at).getTime() >= hourAgo &&
      m.players.some((p) => p.policy.name === policyName),
  );
}

type SortKey =
  | "name"
  | "current"
  | "best"
  | "seasons"
  | "matches"
  | "rank"
  | "vor";

type AggregatedSeason = {
  seasonName: string;
  matchCount: number;
  bestRank: number | null;
  totalRanked: number;
};

function aggregateSeasons(seasons: MyPolicySeason[]): AggregatedSeason[] {
  const byName = new Map<string, AggregatedSeason>();
  for (const s of seasons) {
    const existing = byName.get(s.season_name);
    if (existing) {
      existing.matchCount += s.match_count;
      if (
        s.rank != null &&
        (existing.bestRank == null || s.rank < existing.bestRank)
      ) {
        existing.bestRank = s.rank;
        existing.totalRanked = s.total_ranked;
      }
    } else {
      byName.set(s.season_name, {
        seasonName: s.season_name,
        matchCount: s.match_count,
        bestRank: s.rank ?? null,
        totalRanked: s.total_ranked,
      });
    }
  }
  return [...byName.values()];
}

function ActiveSeasonsList({
  seasons,
  currentVersionRank,
}: {
  seasons: MyPolicySeason[];
  currentVersionRank?: { rank: number; total: number } | null;
}) {
  const [expanded, setExpanded] = useState(false);
  const aggregated = useMemo(() => aggregateSeasons(seasons), [seasons]);
  if (aggregated.length === 0) return null;

  const MAX_VISIBLE = 3;
  const visible = expanded ? aggregated : aggregated.slice(0, MAX_VISIBLE);
  const hasMore = aggregated.length > MAX_VISIBLE;

  return (
    <div className="mt-1 pl-4">
      {visible.map((s, i) => {
        return (
          <div key={s.seasonName} className={i > 0 ? "mt-0.5" : undefined}>
            <StyledLink
              href={seasonRoute(s.seasonName)}
              className="text-foreground-muted hover:text-foreground text-xs no-underline"
            >
              <span className="font-medium">{s.seasonName}</span>
              {i === 0 && currentVersionRank != null && (
                <>
                  {" — "}
                  <span className="text-accent-strong">
                    #{currentVersionRank.rank}
                  </span>
                  /{currentVersionRank.total}
                </>
              )}
              {" — "}
              {s.matchCount} matches
            </StyledLink>
          </div>
        );
      })}
      {hasMore && (
        <button
          onClick={() => setExpanded((e) => !e)}
          className="text-foreground-muted hover:text-foreground mt-0.5 cursor-pointer text-xs"
        >
          {expanded ? "show less" : `+${aggregated.length - MAX_VISIBLE} more`}
        </button>
      )}
    </div>
  );
}

export function LineagesTable({
  policies,
  enrichedMatches,
  allMatches,
  currentVersionRank,
  liveSeasonNames,
}: {
  policies: MyPolicySummary[];
  enrichedMatches: RecentMatchSummary[];
  allMatches: SeasonMatchSummary[];
  currentVersionRank?: { rank: number; total: number } | null;
  liveSeasonNames?: Set<string>;
}) {
  const [sortKey, setSortKey] = useState<SortKey>("matches");
  const [sortDesc, setSortDesc] = useState(true);

  if (policies.length === 0) return null;

  const scoresByVersionId = new Map<string, number[]>();
  for (const m of enrichedMatches) {
    if (m.status === "completed" && m.score != null) {
      const scores = scoresByVersionId.get(m.policy_version_id) ?? [];
      scores.push(m.score);
      scoresByVersionId.set(m.policy_version_id, scores);
    }
  }

  // Only the current (most recently versioned) policy shows evolution chips
  const currentPolicyId = policies.reduce((best, p) =>
    p.latest_version > best.latest_version ? p : best,
  ).policy_id;

  const rows = policies.map((p) => {
    const season = findBestRankedSeason(p.seasons);
    const bestVersion = findBestVersion(p.policy_name, allMatches);
    const totalMatches = p.seasons.reduce((s, sz) => s + sz.match_count, 0);
    const recentScores = scoresByVersionId.get(p.latest_version_id) ?? [];
    const isBestCurrent =
      bestVersion != null && bestVersion.version === p.latest_version;
    const isCurrent = p.policy_id === currentPolicyId;

    // Compute per-version average scores, newest-first, for improvement streak
    const versionScoreMap = new Map<number, number[]>();
    for (const m of allMatches) {
      if (m.status !== "completed") continue;
      for (const pl of m.players) {
        if (
          pl.policy.name === p.policy_name &&
          pl.policy.version != null &&
          pl.score != null
        ) {
          const scores = versionScoreMap.get(pl.policy.version) ?? [];
          scores.push(pl.score);
          versionScoreMap.set(pl.policy.version, scores);
        }
      }
    }
    const versionAvgScores = [...versionScoreMap.entries()]
      .sort(([a], [b]) => b - a) // newest version first
      .map(([, scores]) => scores.reduce((s, v) => s + v, 0) / scores.length);

    const allChips = computeChips({
      recentScores,
      currentRank: season?.rank ?? null,
      totalRanked: season?.total_ranked ?? 0,
      currentVersionScore: versionAvgScores[0] ?? null,
      previousVersionScore: versionAvgScores[1] ?? null,
      scoreStddev: null,
      matchCount: season?.match_count ?? 0,
      bestVersionIsCurrent: isBestCurrent,
      versionCount: p.version_count,
      versionAvgScores,
    });
    const chips = isCurrent
      ? allChips
      : allChips.filter((c) => c.type !== "improving");
    const playing = isPlaying(p.policy_name, allMatches);
    // Only show seasons that are currently live (in_progress)
    const liveSeasons = p.seasons.filter(
      (s) =>
        !s.retired && (!liveSeasonNames || liveSeasonNames.has(s.season_name)),
    );

    return {
      policy: p,
      season,
      bestVersion,
      totalMatches,
      chips,
      playing,
      liveSeasons,
    };
  });

  const sorted = [...rows].sort((a, b) => {
    let cmp = 0;
    switch (sortKey) {
      case "name":
        cmp = a.policy.policy_name.localeCompare(b.policy.policy_name);
        break;
      case "current":
        cmp = a.policy.latest_version - b.policy.latest_version;
        break;
      case "best":
        cmp = (a.bestVersion?.version ?? 0) - (b.bestVersion?.version ?? 0);
        break;
      case "seasons":
        cmp = a.policy.seasons.length - b.policy.seasons.length;
        break;
      case "matches":
        cmp = a.totalMatches - b.totalMatches;
        break;
      case "rank":
        cmp = (a.season?.rank ?? Infinity) - (b.season?.rank ?? Infinity);
        break;
      case "vor":
        cmp = (a.season?.score ?? -Infinity) - (b.season?.score ?? -Infinity);
        break;
    }
    return sortDesc ? -cmp : cmp;
  });

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDesc((d) => !d);
    } else {
      setSortKey(key);
      setSortDesc(key === "rank" ? false : true);
    }
  };

  return (
    <div>
      <h2 className="text-foreground mb-3 text-lg font-semibold">Lineages</h2>
      <div className="overflow-x-auto">
        <Table theme="ink">
          <TableHeader>
            <TH sorted={sortKey === "name"} onSort={() => handleSort("name")}>
              Policy
            </TH>
            <TH
              sorted={sortKey === "current"}
              onSort={() => handleSort("current")}
            >
              Current
            </TH>
            <TH sorted={sortKey === "best"} onSort={() => handleSort("best")}>
              Best
            </TH>
            <TH
              sorted={sortKey === "seasons"}
              onSort={() => handleSort("seasons")}
            >
              Seasons
            </TH>
            <TH
              sorted={sortKey === "matches"}
              onSort={() => handleSort("matches")}
            >
              Matches
            </TH>
            <TH sorted={sortKey === "rank"} onSort={() => handleSort("rank")}>
              Top Rank
            </TH>
            <TH sorted={sortKey === "vor"} onSort={() => handleSort("vor")}>
              VoR
            </TH>
          </TableHeader>
          <TableBody>
            {sorted.map(
              ({
                policy: p,
                season,
                bestVersion,
                totalMatches,
                chips,
                playing,
                liveSeasons,
              }) => (
                <TR key={p.policy_id}>
                  <TD>
                    <div>
                      <div className="flex items-center gap-2">
                        {playing && (
                          <span
                            className="ink-pulse bg-ink-sage inline-block h-2 w-2 shrink-0 rounded-full"
                            title="Currently playing"
                          />
                        )}
                        <StyledLink
                          href={policyOverviewRoute(p.policy_id)}
                          className="font-medium"
                        >
                          {p.policy_name}
                        </StyledLink>
                      </div>
                      {chips.length > 0 && (
                        <div className="mt-0.5">
                          <PolicyChips chips={chips} />
                        </div>
                      )}
                    </div>
                    <ActiveSeasonsList
                      seasons={liveSeasons}
                      currentVersionRank={currentVersionRank}
                    />
                  </TD>
                  <TD>
                    <StyledLink
                      href={policyRoute({
                        policyName: p.policy_name,
                        version: p.latest_version,
                      })}
                    >
                      v{p.latest_version}
                    </StyledLink>
                  </TD>
                  <TD>
                    {bestVersion ? (
                      <StyledLink
                        href={policyRoute({
                          policyName: p.policy_name,
                          version: bestVersion.version,
                        })}
                      >
                        v{bestVersion.version}
                      </StyledLink>
                    ) : (
                      <span className="text-foreground-muted">{"\u2014"}</span>
                    )}
                  </TD>
                  <TD>
                    <span className="text-foreground-muted text-xs">
                      {p.seasons.length}
                    </span>
                  </TD>
                  <TD>
                    <span className="text-foreground-muted text-xs">
                      {totalMatches}
                    </span>
                  </TD>
                  <TD>
                    {season?.rank != null ? (
                      <span>
                        <StyledLink href={seasonRoute(season.season_name)}>
                          #{season.rank}
                        </StyledLink>
                        <span className="text-foreground-muted text-xs">
                          /{season.total_ranked}
                        </span>
                      </span>
                    ) : (
                      <span className="text-foreground-muted">{"\u2014"}</span>
                    )}
                  </TD>
                  <TD>
                    {season?.score != null ? (
                      <span className="font-medium">
                        {formatVoR(season.score)}
                        {season.rank != null && season.total_ranked > 1 && (
                          <span className="text-foreground-muted ml-1 text-xs font-normal">
                            P
                            {100 -
                              Math.ceil(
                                (season.rank / season.total_ranked) * 100,
                              )}
                          </span>
                        )}
                      </span>
                    ) : (
                      <span className="text-foreground-muted">{"\u2014"}</span>
                    )}
                  </TD>
                </TR>
              ),
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
