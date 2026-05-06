import type {
  FreeplayResultEntry,
  MyPolicySummary,
  SeasonMatchSummary,
} from "@observatory/lib/api";

export type Insight = {
  headline: string;
  detail: string;
  suggestion: string;
  codeSnippet?: string;
};

/**
 * Derive the single most actionable insight from match data.
 * Returns null if insufficient data (< 5 completed matches).
 */
export function deriveInsight(params: {
  policies: MyPolicySummary[];
  enrichedMatches: SeasonMatchSummary[];
  freeplayResults?: FreeplayResultEntry[];
}): Insight | null {
  const { policies, enrichedMatches, freeplayResults } = params;
  if (policies.length === 0) return null;

  const latestPolicy = policies.reduce((best, p) =>
    p.latest_version > best.latest_version ? p : best,
  );
  const policyName = latestPolicy.policy_name;
  const latestVersionId = latestPolicy.latest_version_id;
  const latestVersion = latestPolicy.latest_version;

  // Get completed matches involving the user's latest policy version
  const userMatches = enrichedMatches.filter(
    (m) =>
      m.status === "completed" &&
      m.players.some((p) => p.policy.id === latestVersionId),
  );

  if (userMatches.length < 3) return null;

  // Extract user scores from matches
  const userScores = userMatches
    .map((m) => {
      const player = m.players.find((p) => p.policy.id === latestVersionId);
      return player?.score ?? null;
    })
    .filter((s): s is number => s != null);

  if (userScores.length < 3) return null;

  const avgScore = userScores.reduce((a, b) => a + b, 0) / userScores.length;

  // --- Priority 1: Version regression ---
  // Prefer VoR from freeplay leaderboard for version comparisons
  if (latestPolicy.version_count > 1) {
    let currentVoR: number | null = null;
    let prevVoR: number | null = null;
    let prevVersion: number | null = null;

    if (freeplayResults && freeplayResults.length > 0) {
      // Use VoR scores from freeplay leaderboard
      const versionVoR: { version: number; score: number }[] = [];
      for (const r of freeplayResults) {
        const entry = r.leaderboard;
        if (
          entry.policy.name === policyName &&
          entry.policy.version != null &&
          entry.matches > 0
        ) {
          versionVoR.push({
            version: entry.policy.version,
            score: entry.score,
          });
        }
      }
      versionVoR.sort((a, b) => b.version - a.version);
      const latestEntry = versionVoR.find((v) => v.version === latestVersion);
      const prevEntry = versionVoR.find((v) => v.version < latestVersion);
      if (latestEntry) currentVoR = latestEntry.score;
      if (prevEntry) {
        prevVoR = prevEntry.score;
        prevVersion = prevEntry.version;
      }
    } else {
      // Fallback to raw match score averages
      currentVoR = avgScore;
      const prevVersionMatches = enrichedMatches.filter(
        (m) =>
          m.status === "completed" &&
          m.players.some(
            (p) =>
              p.policy.name === policyName &&
              p.policy.version != null &&
              p.policy.version < latestVersion &&
              p.policy.id !== latestVersionId,
          ),
      );
      if (prevVersionMatches.length >= 3) {
        const prevScores = prevVersionMatches
          .map((m) => {
            const p = m.players.find(
              (p) =>
                p.policy.name === policyName &&
                p.policy.version != null &&
                p.policy.version < latestVersion,
            );
            return p?.score ?? null;
          })
          .filter((s): s is number => s != null);
        if (prevScores.length >= 3) {
          prevVoR = prevScores.reduce((a, b) => a + b, 0) / prevScores.length;
          prevVersion = latestVersion - 1;
        }
      }
    }

    if (
      currentVoR != null &&
      prevVoR != null &&
      prevVersion != null &&
      prevVoR - currentVoR > 0.3
    ) {
      const fmtCur =
        currentVoR >= 0 ? `+${currentVoR.toFixed(1)}` : currentVoR.toFixed(1);
      const fmtPrev =
        prevVoR >= 0 ? `+${prevVoR.toFixed(1)}` : prevVoR.toFixed(1);
      return {
        headline: `v${latestVersion} is underperforming v${prevVersion}`,
        detail: `VoR dropped from ${fmtPrev} to ${fmtCur} (${(prevVoR - currentVoR).toFixed(1)} regression).`,
        suggestion:
          "Consider reverting your last change or investigating what broke.",
        codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
      };
    }
  }

  // --- Priority 2: Opponent weakness ---
  // Only consider recent matches for opponent analysis — historical matchups
  // against old policy versions aren't actionable.
  const recentUserMatches = userMatches.slice(-200);
  const opponentStats = new Map<
    string,
    { wins: number; losses: number; totalScore: number; count: number }
  >();
  for (const m of recentUserMatches) {
    const userPlayer = m.players.find((p) => p.policy.id === latestVersionId);
    if (!userPlayer || userPlayer.score == null) continue;
    for (const opp of m.players) {
      if (opp.policy.id === latestVersionId) continue;
      const oppName = opp.policy.name ?? opp.policy.id.slice(0, 8);
      const stats = opponentStats.get(oppName) ?? {
        wins: 0,
        losses: 0,
        totalScore: 0,
        count: 0,
      };
      stats.count++;
      stats.totalScore += userPlayer.score;
      if (userPlayer.score > 0) stats.wins++;
      else stats.losses++;
      opponentStats.set(oppName, stats);
    }
  }

  let worstOpponent: {
    name: string;
    winRate: number;
    avgScore: number;
    count: number;
  } | null = null;
  for (const [name, stats] of opponentStats) {
    if (stats.count < 5) continue;
    const winRate = stats.wins / stats.count;
    const avg = stats.totalScore / stats.count;
    if (winRate < 0.3 && (!worstOpponent || winRate < worstOpponent.winRate)) {
      worstOpponent = { name, winRate, avgScore: avg, count: stats.count };
    }
  }

  if (worstOpponent) {
    const fmtAvg =
      worstOpponent.avgScore >= 0
        ? `+${worstOpponent.avgScore.toFixed(1)}`
        : worstOpponent.avgScore.toFixed(1);
    const fmtOverall =
      avgScore >= 0 ? `+${avgScore.toFixed(1)}` : avgScore.toFixed(1);
    return {
      headline: `Struggling against ${worstOpponent.name}`,
      detail: `You average ${fmtAvg} VoR against them over ${worstOpponent.count} matches (${fmtOverall} overall).`,
      suggestion: `Study ${worstOpponent.name}'s replays to find exploitable patterns.`,
      codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
    };
  }

  // --- Priority 3: Rank stagnation ---
  const bestSeason = latestPolicy.seasons.find((s) => s.rank != null);
  if (bestSeason && bestSeason.match_count >= 10 && userScores.length >= 10) {
    // Check if recent scores are flat (low variance around the mean)
    const recentScores = userScores.slice(0, 10);
    const recentAvg =
      recentScores.reduce((a, b) => a + b, 0) / recentScores.length;
    const variance =
      recentScores.reduce((s, v) => s + (v - recentAvg) ** 2, 0) /
      recentScores.length;
    if (Math.sqrt(variance) < 0.3) {
      return {
        headline: `Stuck at #${bestSeason.rank}`,
        detail: `Your last ${recentScores.length} matches show little variation. A strategy change could break through.`,
        suggestion:
          "Review your recent replays to spot patterns, then upload a fresh approach.",
        codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
      };
    }
  }

  // --- Priority 4: Approaching milestone ---
  if (bestSeason && bestSeason.rank != null && bestSeason.total_ranked > 0) {
    const top10Threshold = Math.ceil(bestSeason.total_ranked * 0.1);
    if (
      bestSeason.rank > top10Threshold &&
      bestSeason.rank <= top10Threshold + 2
    ) {
      return {
        headline: `${bestSeason.rank - top10Threshold} position${bestSeason.rank - top10Threshold > 1 ? "s" : ""} from top 10%`,
        detail: `You're ranked #${bestSeason.rank} of ${bestSeason.total_ranked}. A small improvement could push you into the top tier.`,
        suggestion: "Focus on consistency to climb the last few positions.",
        codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
      };
    }
    if (bestSeason.rank <= 5 && bestSeason.rank > 1) {
      return {
        headline: `${bestSeason.rank - 1} position${bestSeason.rank > 2 ? "s" : ""} from #1`,
        detail: `You're ranked #${bestSeason.rank} of ${bestSeason.total_ranked}. The top is within reach.`,
        suggestion:
          "Analyze the top-ranked policies in match replays to find your edge.",
        codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
      };
    }
  }

  // --- Priority 5: Evolution streak (fallback) ---
  if (latestPolicy.version_count >= 3) {
    let versionAvgs: { version: number; avg: number }[] = [];

    if (freeplayResults && freeplayResults.length > 0) {
      for (const r of freeplayResults) {
        const entry = r.leaderboard;
        if (
          entry.policy.name === policyName &&
          entry.policy.version != null &&
          entry.matches > 0
        ) {
          versionAvgs.push({
            version: entry.policy.version,
            avg: entry.score,
          });
        }
      }
      versionAvgs.sort((a, b) => b.version - a.version);
    }

    if (versionAvgs.length === 0) {
      // Fallback to raw match scores
      const versionScores = new Map<number, number[]>();
      for (const m of enrichedMatches) {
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
      versionAvgs = [...versionScores.entries()]
        .sort(([a], [b]) => b - a)
        .map(([v, scores]) => ({
          version: v,
          avg: scores.reduce((s, x) => s + x, 0) / scores.length,
        }));
    }

    if (versionAvgs.length >= 3) {
      let evoStreak = 1;
      for (let i = 0; i < versionAvgs.length - 1; i++) {
        if (versionAvgs[i].avg > versionAvgs[i + 1].avg) evoStreak++;
        else break;
      }
      if (evoStreak >= 3) {
        return {
          headline: `${evoStreak}-version evolution streak`,
          detail: `Each of your last ${evoStreak} versions outperformed the one before it.`,
          suggestion:
            "Your iteration loop is working — keep pushing with another version.",
          codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
        };
      }
    }
  }

  // Generic fallback
  const fmtAvg =
    avgScore >= 0 ? `+${avgScore.toFixed(1)}` : avgScore.toFixed(1);
  return {
    headline: `${userScores.length} matches played, avg ${fmtAvg} VoR`,
    detail: `Your latest version v${latestVersion} has played ${userScores.length} matches in this season.`,
    suggestion: "Upload a new version to test improvements.",
    codeSnippet: `cogames upload --policy "class=your.PolicyClass" --name "${policyName}"`,
  };
}
