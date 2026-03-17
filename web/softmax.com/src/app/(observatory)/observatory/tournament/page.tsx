import { Metadata } from "next";
import { redirect } from "next/navigation";

import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { seasonRoute } from "@observatory/lib/routes";
import { seasonTabModeForTournamentType } from "@observatory/lib/tournament/tabMode";

export default async function TournamentPage({
  searchParams,
}: PageProps<"/observatory/tournament">) {
  const repo = await getRepo();
  const seasons = await repo.getSeasons();
  if (seasons.length === 0) {
    return (
      <div className="mx-auto flex max-w-5xl justify-center p-6 py-16">
        <ServerDebugDrain />
        <div className="text-foreground-muted">No seasons found</div>
      </div>
    );
  }

  const params = await searchParams;
  const requestedMode =
    params.mode === "tournament" ? "tournament" : "freeplay";
  const modeSeasons = seasons.filter(
    (season) =>
      seasonTabModeForTournamentType(season.tournament_type) === requestedMode,
  );
  if (modeSeasons.length === 0) {
    return (
      <div className="mx-auto flex max-w-5xl justify-center p-6 py-16">
        <ServerDebugDrain />
        <div className="text-foreground-muted">
          No {requestedMode} seasons found
        </div>
      </div>
    );
  }
  const defaultSeason =
    modeSeasons.find((season) => season.is_default) ?? modeSeasons[0];
  redirect(seasonRoute(defaultSeason.name, { mode: requestedMode }));
}

export const metadata: Metadata = {
  title: "Tournaments | Observatory",
};
