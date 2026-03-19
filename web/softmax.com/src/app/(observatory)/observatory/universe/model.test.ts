import { describe, expect, it } from "vitest";

import type { SeasonDetail } from "@observatory/lib/api";

import {
  buildUniverseGameCards,
  buildUniverseStageCards,
  pickUniverseSeason,
} from "./model";

describe("pickUniverseSeason", () => {
  it("prefers canonical seasons of the requested type", () => {
    const seasons = [
      {
        name: "beta-tournament",
        tournament_type: "team",
        canonical: false,
      },
      {
        name: "canonical-team",
        tournament_type: "team",
        canonical: true,
      },
      {
        name: "beta-freeplay",
        tournament_type: "freeplay",
        canonical: true,
      },
    ] as const satisfies Array<{
      canonical: boolean;
      name: string;
      tournament_type: "freeplay" | "team";
    }>;

    expect(pickUniverseSeason(seasons, "team")?.name).toBe("canonical-team");
    expect(pickUniverseSeason(seasons, "freeplay")?.name).toBe("beta-freeplay");
  });
});

describe("buildUniverseStageCards", () => {
  it("derives compact stage cards from tournament progress", () => {
    const cards = buildUniverseStageCards(
      [
        {
          index: 1,
          name: "Play-ins: one-player",
          kind: "policy_eval",
          description: "1-policy teams, 3 matches per combo, keep top 16",
          input_pool: "stage-1",
          output_pool: "stage-2",
          status: "complete",
        },
        {
          index: 4,
          name: "Sampling: eight-player",
          kind: "sample_teams",
          description:
            "Sample 24 random 8-policy teams weighted by score (with replacement)",
          input_pool: "sample-1",
          output_pool: "team-round-1",
          status: "complete",
        },
        {
          index: 7,
          name: "Final scoring",
          kind: "score_policies",
          description:
            "Score policies by sum of top 4 team placements; lower is better.",
          input_pool: "team-round-3",
          output_pool: "policy-scores-1",
          status: "complete",
        },
      ],
      [
        {
          name: "stage-1",
          policy_count: 17,
          match_count: 51,
          completion_pct: 100,
          team_count: null,
          eliminated_count: null,
        },
        {
          name: "stage-2",
          policy_count: 16,
          match_count: 245,
          completion_pct: 98,
          team_count: null,
          eliminated_count: null,
        },
        {
          name: "sample-1",
          policy_count: 10,
          match_count: 0,
          completion_pct: 0,
          team_count: null,
          eliminated_count: null,
        },
        {
          name: "team-round-1",
          policy_count: 10,
          match_count: 57,
          completion_pct: 95,
          team_count: 24,
          eliminated_count: 19,
        },
        {
          name: "team-round-3",
          policy_count: 10,
          match_count: 0,
          completion_pct: 0,
          team_count: 5,
          eliminated_count: 0,
        },
        {
          name: "policy-scores-1",
          policy_count: 9,
          match_count: 0,
          completion_pct: 0,
          team_count: null,
          eliminated_count: null,
        },
      ],
    );

    expect(cards).toEqual([
      expect.objectContaining({
        phaseLabel: "Play-ins",
        shortTitle: "One-player",
        entrantCount: 17,
        exitCount: 16,
      }),
      expect.objectContaining({
        phaseLabel: "Sampling",
        shortTitle: "Eight-player",
        entrantLabel: "Starting policies",
        exitLabel: "Resulting teams",
        exitCount: 24,
      }),
      expect.objectContaining({
        phaseLabel: null,
        shortTitle: "Final scoring",
        entrantLabel: "Starting teams",
        exitLabel: "Resulting policies",
        entrantCount: 5,
        exitCount: 9,
      }),
    ]);
  });
});

describe("buildUniverseGameCards", () => {
  it("ranks seasons by match count and builds observatory links", () => {
    const cards = buildUniverseGameCards([
      {
        name: "beta-teams",
        display_name: "CvC Tournament",
        summary: "Tournament summary",
        status: "complete",
        canonical: true,
        is_default: false,
        tournament_type: "team",
        entrant_count: 17,
        active_entrant_count: 17,
        match_count: 1381,
        stage_count: 7,
        created_at: "2026-03-03T18:48:29.455281+00:00",
      },
      {
        name: "beta-no-clips",
        display_name: "CvC No Clips",
        summary: "No clips summary",
        status: "in_progress",
        canonical: false,
        is_default: false,
        tournament_type: "freeplay",
        entrant_count: 12,
        active_entrant_count: 8,
        match_count: 2104,
        stage_count: 3,
        created_at: "2026-03-18T18:44:10.429377+00:00",
      },
      {
        name: "beta-cvc",
        display_name: "CvC Freeplay",
        summary: "Freeplay summary",
        status: "in_progress",
        canonical: true,
        is_default: true,
        tournament_type: "freeplay",
        entrant_count: 39,
        active_entrant_count: 14,
        match_count: 1456,
        stage_count: 2,
        created_at: "2026-03-17T18:44:10.429377+00:00",
      },
    ] as SeasonDetail[]);

    expect(cards[0]).toEqual(
      expect.objectContaining({
        href: "/observatory/freeplay/beta-no-clips",
        label: "CvC No Clips",
        meta: "Freeplay",
      }),
    );
    expect(cards[1]).toEqual(
      expect.objectContaining({
        href: "/observatory/freeplay/beta-cvc",
        label: "CvC Freeplay",
        meta: "Freeplay",
      }),
    );
    expect(cards[2]).toEqual(
      expect.objectContaining({
        href: "/observatory/tournament/beta-teams",
        label: "CvC Tournament",
        meta: "Tournament",
      }),
    );
  });
});
