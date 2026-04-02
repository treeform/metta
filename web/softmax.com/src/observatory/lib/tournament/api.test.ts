import { describe, expect, it, vi } from "vitest";

import type { ProgressResponse, StageStats } from "@observatory/lib/api";
import { ApiError } from "@observatory/lib/repo";
import type { Repo } from "@observatory/lib/repo";

import { getSeasonStageContext } from "./api";

function buildProgressResponse(): ProgressResponse {
  return {
    phase: "policy_eval",
    phase_detail: { pool: "stage-1", stage_index: 1 },
    stages: [
      {
        name: "stage-1",
        policy_count: 17,
        match_count: 0,
        completion_pct: 0,
        team_count: null,
        eliminated_count: null,
      },
      {
        name: "stage-2",
        policy_count: 0,
        match_count: 0,
        completion_pct: 0,
        team_count: null,
        eliminated_count: null,
      },
      {
        name: "team-round-1",
        policy_count: 0,
        match_count: 0,
        completion_pct: 0,
        team_count: 8,
        eliminated_count: 0,
      },
    ],
    stage_flow: [
      {
        index: 1,
        name: "Play-ins: one-player",
        kind: "policy_eval",
        description: "Seed the first stage",
        input_pool: "stage-1",
        output_pool: "stage-2",
        status: "active",
      },
      {
        index: 2,
        name: "Playoffs: eight-player",
        kind: "team_eval",
        description: "Evaluate teams",
        input_pool: "team-round-1",
        output_pool: "policy-scores-1",
        status: "pending",
      },
    ],
    started: true,
  };
}

function buildEntryStages(policyCount: number): StageStats[] {
  return [
    {
      name: "entry",
      policy_count: policyCount,
      match_count: 0,
      completion_pct: 0,
      team_count: null,
      eliminated_count: null,
    },
  ];
}

describe("getSeasonStageContext", () => {
  it("uses available progress when the fetched stage list is temporarily incomplete", async () => {
    const progress = buildProgressResponse();
    const repo = {
      getSeasonStages: vi.fn(async () => buildEntryStages(17)),
      getSeasonProgress: vi.fn(async () => progress),
    } as unknown as Repo;

    const context = await getSeasonStageContext(repo, "beta-teams-tiny-fixed");

    expect(context.teamSeason).toBe(true);
    expect(context.progress).toEqual(progress);
    expect(context.stages.map((stage) => stage.name)).toEqual([
      "stage-1",
      "stage-2",
      "team-round-1",
    ]);
    expect(context.selectedStage).toBe("stage-1");
    expect(context.selectedStageKind).toBe("policy_eval");
    expect(context.hasTeams).toBe(true);
  });

  it("keeps unstarted team tournaments classified as team seasons", async () => {
    const repo = {
      getSeasonStages: vi.fn(async () => buildEntryStages(16)),
      getSeasonProgress: vi.fn(async () => ({
        phase: "policy_eval",
        phase_detail: {
          pool: "stage-1",
          stage_index: 1,
        },
        stages: [
          {
            name: "stage-1",
            policy_count: 0,
            match_count: 0,
            completion_pct: 0,
            team_count: null,
            eliminated_count: null,
          },
        ],
        stage_flow: [
          {
            index: 1,
            name: "Play-ins: one-player",
            kind: "policy_eval",
            description: "keep top 16",
            input_pool: "stage-1",
            output_pool: "stage-2",
            status: "active",
          },
          {
            index: 4,
            name: "Sampling: eight-player",
            kind: "sample_teams",
            description: "sample teams",
            input_pool: "sample-1",
            output_pool: "team-round-1",
            status: "pending",
          },
          {
            index: 7,
            name: "Final scoring",
            kind: "score_policies",
            description: "score policies",
            input_pool: "team-round-3",
            output_pool: "policy-scores-1",
            status: "pending",
          },
        ],
        started: false,
      })),
    } as unknown as Repo;

    const context = await getSeasonStageContext(repo, "beta-teams-tiny-fixed");

    expect(context.teamSeason).toBe(true);
    expect(context.progress?.started).toBe(false);
    expect(context.scorePoliciesPool).toBe("policy-scores-1");
  });

  it("treats progress as optional for freeplay seasons", async () => {
    const repo = {
      getSeasonStages: vi.fn(async () => buildEntryStages(12)),
      getSeasonProgress: vi.fn(async () => {
        throw new ApiError(
          "Progress not available for this season type",
          false,
        );
      }),
    } as unknown as Repo;

    const context = await getSeasonStageContext(repo, "beta-cvc");

    expect(context.teamSeason).toBe(false);
    expect(context.progress).toBeNull();
    expect(context.stages.map((stage) => stage.name)).toEqual(["entry"]);
  });

  it("ignores transient progress failures for freeplay seasons", async () => {
    const repo = {
      getSeasonStages: vi.fn(async () => buildEntryStages(12)),
      getSeasonProgress: vi.fn(async () => {
        throw new ApiError(
          "Observatory is temporarily unreachable — please try again in a moment.",
          true,
        );
      }),
    } as unknown as Repo;

    const context = await getSeasonStageContext(repo, "beta-cvc");

    expect(context.teamSeason).toBe(false);
    expect(context.progress).toBeNull();
    expect(context.stages.map((stage) => stage.name)).toEqual(["entry"]);
  });
});
