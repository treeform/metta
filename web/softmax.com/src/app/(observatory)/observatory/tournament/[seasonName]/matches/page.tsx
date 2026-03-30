import { createLoader } from "nuqs/server";

import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { getSeasonStageContext } from "@observatory/lib/tournament/api";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";

import { stageFlowLabel } from "../stageSelection";
import { MatchesContent } from "./MatchesContent";
import { MatchFilters } from "./MatchFilters";
import { nuqsParams } from "./searchParams";

const parseSearchParams = createLoader(nuqsParams);
const MATCHES_PAGE_SIZE = 50;

export default async function MatchesPage(
  params: PageProps<"/observatory/tournament/[seasonName]/matches">,
) {
  const { seasonName } = await params.params;
  const repo = await getRepo();
  const parsed = await parseSearchParams(params.searchParams);

  const [policies, stageContext, season] = await Promise.all([
    repo.getSeasonPolicies(seasonName),
    getSeasonStageContext(repo, seasonName, parsed.stage),
    repo.getSeason(seasonName),
  ]);
  const mode: SeasonTabMode = stageContext.teamSeason
    ? "tournament"
    : "freeplay";
  const selectedStage = stageContext.selectedStage;
  const selectedFlowStage = selectedStage
    ? stageContext.progress?.stage_flow.find(
        (stage) => stage.input_pool === selectedStage,
      )
    : null;
  const selectedStageTitle = selectedFlowStage
    ? stageFlowLabel(selectedFlowStage)
    : null;
  const selectedStageStatus = selectedStage ? selectedFlowStage?.status : null;
  const poolNames = selectedStage
    ? [selectedStage]
    : parsed.pool_names.length > 0
      ? parsed.pool_names
      : undefined;

  if (selectedStage && selectedStageStatus === "pending") {
    return (
      <div>
        <ServerDebugDrain />
        <MatchFilters policies={policies} />
        <div className="text-foreground-muted py-4">
          This stage has not started yet.
        </div>
      </div>
    );
  }

  const filteredMatches = await repo.getSeasonMatches(seasonName, {
    limit: MATCHES_PAGE_SIZE,
    offset: parsed.match_page * MATCHES_PAGE_SIZE,
    pool_names: poolNames,
    policy_version_ids:
      parsed.policy_version_ids.length > 0
        ? parsed.policy_version_ids
        : undefined,
  });

  const selectedStageStats = selectedStage
    ? stageContext.stages.find((stage) => stage.name === selectedStage)
    : null;
  const hasMatchPhase = selectedStageStats
    ? selectedStageStats.match_count > 0
    : false;

  const emptyMessage =
    selectedStage && !hasMatchPhase
      ? `No matches in this phase (${selectedStageTitle ?? selectedStage}).`
      : undefined;

  return (
    <>
      <ServerDebugDrain />
      <MatchesContent
        seasonName={seasonName}
        mode={mode}
        policies={policies}
        matches={filteredMatches}
        poolNames={poolNames}
        policyVersionIds={parsed.policy_version_ids}
        availablePoolNames={season?.pools.map((p) => p.name)}
        stage={parsed.stage || undefined}
        matchPage={parsed.match_page}
        pageSize={MATCHES_PAGE_SIZE}
        emptyMessage={emptyMessage}
      />
    </>
  );
}
