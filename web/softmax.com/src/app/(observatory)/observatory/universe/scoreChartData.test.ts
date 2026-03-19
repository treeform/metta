import { describe, expect, it, vi } from "vitest";

import type { Repo } from "@observatory/lib/repo";

import { loadUniverseStageScoreStatsByPool } from "./scoreChartData";

describe("loadUniverseStageScoreStatsByPool", () => {
  it("uses per-policy team queries when a featured policy list is provided", async () => {
    const getSeasonTeams = vi.fn(
      async (
        _seasonName: string,
        params?: {
          limit?: number;
          offset?: number;
          policy_version_id?: string;
          pool_name?: string;
        },
      ) => {
        if (params?.policy_version_id === "p1") {
          return [
            { score: 10, cogs: [] },
            { score: 20, cogs: [] },
          ];
        }
        if (params?.policy_version_id === "p2") {
          return [{ score: 30, cogs: [] }];
        }
        throw new Error(
          `Unexpected policy filter ${params?.policy_version_id}`,
        );
      },
    );
    const repo = {
      getSeasonTeams,
      getSeasonStageLeaderboard: vi.fn(),
    } as unknown as Repo;

    const statsByPool = await loadUniverseStageScoreStatsByPool(
      repo,
      "season-alpha",
      ["team-stage"],
      new Map([["team-stage", "team_eval"]]),
      ["p1", "p2"],
    );

    expect(getSeasonTeams).toHaveBeenCalledTimes(2);
    expect(getSeasonTeams).toHaveBeenNthCalledWith(1, "season-alpha", {
      pool_name: "team-stage",
      policy_version_id: "p1",
      limit: 200,
      offset: 0,
    });
    expect(getSeasonTeams).toHaveBeenNthCalledWith(2, "season-alpha", {
      pool_name: "team-stage",
      policy_version_id: "p2",
      limit: 200,
      offset: 0,
    });

    const stats = statsByPool.get("team-stage");
    expect(stats?.get("p1")?.mean).toBe(15);
    expect(stats?.get("p1")?.stddev).toBeCloseTo(7.0710678118654755);
    expect(stats?.get("p2")).toEqual({
      mean: 30,
      stddev: 0,
      percentiles: { 50: 30 },
    });
  });

  it("does not widen an empty featured policy list to all policies", async () => {
    const repo = {
      getSeasonTeams: vi.fn(),
      getSeasonStageLeaderboard: vi.fn(),
    } as unknown as Repo;

    const statsByPool = await loadUniverseStageScoreStatsByPool(
      repo,
      "season-alpha",
      ["team-stage", "policy-stage"],
      new Map([
        ["team-stage", "team_eval"],
        ["policy-stage", "policy_eval"],
      ]),
      [],
    );

    expect(repo.getSeasonTeams).not.toHaveBeenCalled();
    expect(repo.getSeasonStageLeaderboard).not.toHaveBeenCalled();
    expect(statsByPool.get("team-stage")).toEqual(new Map());
    expect(statsByPool.get("policy-stage")).toEqual(new Map());
  });
});
