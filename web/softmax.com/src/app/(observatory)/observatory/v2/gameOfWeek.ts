"use client";

import type { DivisionPublic, LeaguePublic } from "@observatory/lib/api";

export const GAME_OF_WEEK_LABEL = "Game of the week";
export const GAME_OF_WEEK_LEAGUE_SLUG = "among-them-daily";

export function findGameOfWeekLeague(
  leagues: LeaguePublic[],
): LeaguePublic | null {
  return (
    leagues.find((league) => league.slug === GAME_OF_WEEK_LEAGUE_SLUG) ?? null
  );
}

export function findGameOfWeekDivision(
  leagues: LeaguePublic[],
  divisions: DivisionPublic[],
): DivisionPublic | null {
  const league = findGameOfWeekLeague(leagues);
  if (!league) return null;
  return (
    divisions
      .filter((division) => division.league.id === league.id)
      .sort((a, b) => a.level - b.level)[0] ?? null
  );
}
