export type SeasonCategory = "competitive" | "freeplay" | "practice";

const PRACTICE_PATTERNS = ["test", "mock", "dev", "debug"];
const COMPETITIVE_PATTERNS = ["team"];

/**
 * Categorise a season by name, optionally refined by tournament type.
 *
 * When tournament_type is available (e.g. from SeasonSummary), pass it for
 * an authoritative answer. When it isn't (e.g. from dashboard data), the
 * function falls back to name-based heuristics.
 */
export function categorizeSeason(
  seasonName: string,
  tournamentType?: string,
): SeasonCategory {
  if (tournamentType === "team") return "competitive";

  const lower = seasonName.toLowerCase();
  if (PRACTICE_PATTERNS.some((p) => lower.includes(p))) return "practice";
  if (
    tournamentType === undefined &&
    COMPETITIVE_PATTERNS.some((p) => lower.includes(p))
  )
    return "competitive";

  return "freeplay";
}

export const SEASON_CATEGORY_LABELS: Record<SeasonCategory, string> = {
  competitive: "Competitive",
  freeplay: "Freeplay",
  practice: "Practice",
};

export const SEASON_CATEGORY_ORDER: SeasonCategory[] = [
  "competitive",
  "freeplay",
  "practice",
];
