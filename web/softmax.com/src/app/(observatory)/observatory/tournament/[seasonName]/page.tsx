import { redirect } from "next/navigation";
import {
  createLoader,
  parseAsArrayOf,
  parseAsInteger,
  parseAsString,
} from "nuqs/server";

import { getRepo } from "@observatory/lib/repo/server";
import { seasonPlayersRoute } from "@observatory/lib/routes";
import { getSeasonStageContext } from "@observatory/lib/tournament/api";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";

import { FreeplayResults } from "./FreeplayResults";
import { StageLeaderboard } from "./StageLeaderboard";
import { StartTournamentButton } from "./StartTournamentButton";

const nuqsParams = {
  stage: parseAsString,
  view: parseAsString,
  search: parseAsString,
  all_versions: parseAsString,
  pool_names: parseAsArrayOf(parseAsString).withDefault([]),
  policy_version_ids: parseAsArrayOf(parseAsString).withDefault([]),
  match_page: parseAsInteger.withDefault(0),
  player_filter: parseAsString,
};
const parseSearchParams = createLoader(nuqsParams);

export default async function SeasonPage({
  params,
  searchParams,
}: PageProps<"/observatory/tournament/[seasonName]">) {
  const { seasonName } = await params;
  const parsed = await parseSearchParams(searchParams);
  const repo = await getRepo();
  const stageContext = await getSeasonStageContext(
    repo,
    seasonName,
    parsed.stage,
  );

  const mode: SeasonTabMode = stageContext.teamSeason
    ? "tournament"
    : "freeplay";

  if (stageContext.teamSeason) {
    const progress = stageContext.progress;

    if (parsed.view !== "leaderboard") {
      redirect(
        seasonPlayersRoute(seasonName, {
          stage: parsed.stage ?? undefined,
          mode,
        }),
      );
    }

    if (!progress || !progress.started) {
      const policyCount = stageContext.stages[0]?.policy_count ?? 0;
      return (
        <div>
          <StartTournamentButton
            seasonName={seasonName}
            policyCount={policyCount}
          />
        </div>
      );
    }

    const leaderboardStage =
      stageContext.selectedStage ??
      stageContext.progress?.stage_flow[0]?.input_pool ??
      stageContext.stages[0]?.name;
    if (!leaderboardStage) {
      return (
        <div>
          <div className="text-foreground-muted text-sm">
            No stages configured.
          </div>
        </div>
      );
    }
    const selectedFlowStage = progress.stage_flow.find(
      (stage) => stage.input_pool === leaderboardStage,
    );
    if (selectedFlowStage?.status === "pending") {
      return (
        <div>
          <div className="text-foreground-muted py-4 text-center">
            This stage has not started yet.
          </div>
        </div>
      );
    }

    return (
      <div>
        <StageLeaderboard
          seasonName={seasonName}
          stage={leaderboardStage}
          stageKind={stageContext.selectedStageKind}
          scorePoliciesPool={stageContext.scorePoliciesPool}
          scorePoliciesDescription={stageContext.scorePoliciesDescription}
        />
      </div>
    );
  }

  return (
    <FreeplayResults
      seasonName={seasonName}
      allVersions={parsed.all_versions === "true"}
      poolNames={parsed.pool_names}
      policyVersionIds={parsed.policy_version_ids}
      playerFilter={parsed.player_filter}
      matchPage={parsed.match_page}
    />
  );
}
