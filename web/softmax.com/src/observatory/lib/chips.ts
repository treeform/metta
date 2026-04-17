export type ChipType =
  | "improving"
  | "rising"
  | "top10"
  | "regressed"
  | "consistent"
  | "new-best"
  | "comeback";

export type ChipTone = "positive" | "warning" | "neutral";

export type Chip = {
  type: ChipType;
  label: string;
  tone: ChipTone;
};

/**
 * Compute data-driven chips for a policy. Returns at most 2 chips.
 *
 * @param recentScores - Recent match scores sorted by time descending (newest first). Only completed matches with scores.
 * @param currentRank - Current rank (1-indexed) or null if unranked
 * @param totalRanked - Total ranked policies in the season
 * @param currentVersionScore - Average score for the current/latest version, or null
 * @param previousVersionScore - Average score for the previous version, or null
 * @param scoreStddev - Standard deviation of scores, or null
 * @param matchCount - Total number of completed matches
 */
export function computeChips(params: {
  recentScores: number[];
  currentRank: number | null;
  totalRanked: number;
  currentVersionScore: number | null;
  previousVersionScore: number | null;
  scoreStddev: number | null;
  matchCount: number;
  bestVersionIsCurrent?: boolean;
  versionCount?: number;
  /** Average scores per version, ordered newest-first (e.g. [v5 avg, v4 avg, v3 avg]) */
  versionAvgScores?: number[];
}): Chip[] {
  const chips: Chip[] = [];
  const {
    recentScores,
    currentRank,
    totalRanked,
    currentVersionScore,
    previousVersionScore,
    scoreStddev,
    matchCount,
    bestVersionIsCurrent,
    versionCount,
    versionAvgScores,
  } = params;

  // Improvement streak: consecutive versions where each improves on the last
  if (versionAvgScores && versionAvgScores.length >= 3) {
    let streak = 1;
    for (let i = 0; i < versionAvgScores.length - 1; i++) {
      if (versionAvgScores[i] > versionAvgScores[i + 1]) streak++;
      else break;
    }
    if (streak >= 3) {
      chips.push({
        type: "improving",
        label: `${streak}v improvement`,
        tone: "positive",
      });
    }
  }

  // Rising: avg of last 5 > avg of previous 5 by >= 0.3
  if (recentScores.length >= 10) {
    const recent5 = recentScores.slice(0, 5);
    const prev5 = recentScores.slice(5, 10);
    const recentAvg = recent5.reduce((a, b) => a + b, 0) / recent5.length;
    const prevAvg = prev5.reduce((a, b) => a + b, 0) / prev5.length;
    if (recentAvg - prevAvg >= 0.3) {
      chips.push({ type: "rising", label: "Rising", tone: "positive" });
    }
  }

  // Top 10%
  if (
    currentRank != null &&
    totalRanked > 0 &&
    currentRank / totalRanked <= 0.1
  ) {
    chips.push({ type: "top10", label: "Top 10%", tone: "positive" });
  }

  // Regressed: current version score < previous by > 0.3
  if (
    currentVersionScore != null &&
    previousVersionScore != null &&
    previousVersionScore - currentVersionScore > 0.3
  ) {
    chips.push({ type: "regressed", label: "Regressed", tone: "warning" });
  }

  // New best: current > previous (and both exist)
  if (
    currentVersionScore != null &&
    previousVersionScore != null &&
    currentVersionScore > previousVersionScore &&
    currentVersionScore - previousVersionScore > 0.1
  ) {
    chips.push({ type: "new-best", label: "New best", tone: "positive" });
  }

  // Comeback: current version is the best, and there are multiple versions
  // (meaning user iterated through a regression and recovered)
  if (
    bestVersionIsCurrent &&
    versionCount != null &&
    versionCount >= 3 &&
    matchCount >= 5
  ) {
    chips.push({ type: "comeback", label: "Comeback", tone: "positive" });
  }

  // Consistent: low stddev with enough matches
  if (scoreStddev != null && scoreStddev < 0.5 && matchCount >= 10) {
    chips.push({ type: "consistent", label: "Consistent", tone: "neutral" });
  }

  // Return at most 2 chips, prioritized by array order
  return chips.slice(0, 2);
}
