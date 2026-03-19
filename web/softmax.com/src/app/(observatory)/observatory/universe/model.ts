import type {
  ProgressResponse,
  SeasonDetail,
  StageStats,
} from "@observatory/lib/api";
import { seasonRoute } from "@observatory/lib/routes";
import {
  seasonTabModeForTournamentType,
  type SeasonTournamentType,
} from "@observatory/lib/tournament/tabMode";
import { buildStageProgressItems } from "@observatory/lib/tournament/viewModels";

type UniverseSeasonLike = Pick<
  SeasonDetail,
  | "active_entrant_count"
  | "canonical"
  | "created_at"
  | "display_name"
  | "is_default"
  | "match_count"
  | "name"
  | "stage_count"
  | "status"
  | "summary"
  | "tournament_type"
>;

export type UniverseGameCard = {
  href: string;
  label: string;
  matchCount: number;
  meta: string;
  stageCount: number;
  status: string;
  summary: string;
  visibleEntrants: number;
};

export type UniverseStageTone = "playins" | "playoffs" | "sampling" | "scoring";

export type UniverseStageCard = ReturnType<
  typeof buildStageProgressItems
>[number] & {
  phaseLabel: string | null;
  shortTitle: string;
  tone: UniverseStageTone;
};

function compareUniverseSeasons(
  left: {
    canonical: boolean;
    created_at?: string;
    is_default?: boolean | null;
  },
  right: {
    canonical: boolean;
    created_at?: string;
    is_default?: boolean | null;
  },
): number {
  const byDefault =
    Number(Boolean(right.is_default)) - Number(Boolean(left.is_default));
  if (byDefault !== 0) return byDefault;

  const byCanonical = Number(right.canonical) - Number(left.canonical);
  if (byCanonical !== 0) return byCanonical;

  return (right.created_at ?? "").localeCompare(left.created_at ?? "");
}

function compareUniverseGameSeasons(
  left: UniverseSeasonLike,
  right: UniverseSeasonLike,
): number {
  const byMatchCount = right.match_count - left.match_count;
  if (byMatchCount !== 0) return byMatchCount;

  return compareUniverseSeasons(left, right);
}

function normalizeStageTitle(title: string) {
  const separatorIndex = title.indexOf(":");
  if (separatorIndex === -1) {
    return { phaseLabel: null, shortTitle: title };
  }

  const phaseLabel = title.slice(0, separatorIndex).trim();
  const rawTitle = title.slice(separatorIndex + 1).trim();
  return {
    phaseLabel,
    shortTitle: rawTitle.charAt(0).toUpperCase() + rawTitle.slice(1),
  };
}

function toneForPhaseLabel(phaseLabel: string | null): UniverseStageTone {
  switch (phaseLabel) {
    case "Play-ins":
      return "playins";
    case "Sampling":
      return "sampling";
    case "Playoffs":
      return "playoffs";
    default:
      return "scoring";
  }
}

function seasonMetaLabel(
  tournamentType: UniverseSeasonLike["tournament_type"],
) {
  return tournamentType === "team" ? "Tournament" : "Freeplay";
}

export function pickUniverseSeason<
  T extends {
    canonical: boolean;
    created_at?: string;
    is_default?: boolean | null;
    tournament_type: SeasonTournamentType;
  },
>(seasons: readonly T[], tournamentType: SeasonTournamentType): T | null {
  return (
    [...seasons]
      .filter((season) => season.tournament_type === tournamentType)
      .sort(compareUniverseSeasons)[0] ?? null
  );
}

export function buildUniverseGameCards(
  seasons: readonly UniverseSeasonLike[],
): UniverseGameCard[] {
  return [...seasons].sort(compareUniverseGameSeasons).map((season) => ({
    href: seasonRoute(season.name, {
      mode: seasonTabModeForTournamentType(season.tournament_type),
    }),
    label: season.display_name,
    matchCount: season.match_count,
    meta: seasonMetaLabel(season.tournament_type),
    stageCount: season.stage_count,
    status: season.status,
    summary: season.summary,
    visibleEntrants: season.active_entrant_count,
  }));
}

export function buildUniverseStageCards(
  stageFlow: ProgressResponse["stage_flow"],
  stages: StageStats[],
): UniverseStageCard[] {
  return buildStageProgressItems(stageFlow, stages).map((item) => {
    const normalizedTitle = normalizeStageTitle(item.title);
    return {
      ...item,
      ...normalizedTitle,
      tone: toneForPhaseLabel(normalizedTitle.phaseLabel),
    };
  });
}
