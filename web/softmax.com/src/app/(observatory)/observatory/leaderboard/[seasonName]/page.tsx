import { redirect } from "next/navigation";

import { seasonLeaderboardRoute } from "@observatory/lib/routes";
import { getRepo } from "@observatory/lib/repo/server";
import { seasonTabModeForTournamentType } from "@observatory/lib/tournament/tabMode";

export default async function SeasonLeaderboardLandingPage({
  params,
}: PageProps<"/observatory/leaderboard/[seasonName]">) {
  const { seasonName } = await params;
  const repo = await getRepo();
  const season = await repo.getSeason(seasonName);
  redirect(
    seasonLeaderboardRoute(seasonName, {
      mode: seasonTabModeForTournamentType(season.tournament_type),
    }),
  );
}
