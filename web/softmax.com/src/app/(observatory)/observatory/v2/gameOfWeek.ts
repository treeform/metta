"use client";

import type { GamePublic, LeaguePublic } from "@observatory/lib/api";

export const GAME_OF_WEEK_LABEL = "Game of the week";
export const GAME_OF_WEEK_LEAGUE_SLUG = "among-them-daily";

export function findGameOfWeekLeague(
  leagues: LeaguePublic[],
): LeaguePublic | null {
  return (
    leagues.find((league) => league.slug === GAME_OF_WEEK_LEAGUE_SLUG) ?? null
  );
}

export function findGameOfWeekGame(
  games: GamePublic[],
  league: LeaguePublic | null,
): GamePublic | null {
  if (!league) return null;
  return games.find((game) => game.id === league.game.id) ?? league.game;
}
