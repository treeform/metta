import { describe, expect, it } from "vitest";

import type { MyMembershipDetail, SeasonSummary } from "@observatory/lib/api";

import {
  selectLatestSubmittedSeasonVersions,
  shouldShowSeasonVersionTag,
} from "./seasonSelection";

describe("selectLatestSubmittedSeasonVersions", () => {
  it("picks the highest submitted version for each season name", () => {
    const memberships: MyMembershipDetail[] = [
      {
        policy_version_id: "pv-1",
        season_name: "beta-cvc",
        season_version: 1,
      },
      {
        policy_version_id: "pv-2",
        season_name: "beta-cvc",
        season_version: 3,
      },
      {
        policy_version_id: "pv-3",
        season_name: "test-season",
        season_version: 1,
      },
    ];
    const seasons: SeasonSummary[] = [
      {
        id: "season-1",
        name: "beta-cvc",
        display_name: "Cogs vs Clips Freeplay",
        summary: "",
        game_description: "",
        version: 7,
        canonical: true,
        is_default: true,
        status: "in_progress",
        created_at: "2026-03-01T00:00:00Z",
        public: true,
        tournament_type: "freeplay",
        compat_version: null,
        pools: [],
        entry_pool: "entry",
        leaderboard_pool: "leaderboard",
      },
      {
        id: "season-2",
        name: "test-season",
        display_name: "Test Season",
        summary: "",
        game_description: "",
        version: 1,
        canonical: true,
        is_default: false,
        status: "in_progress",
        created_at: "2026-03-02T00:00:00Z",
        public: true,
        tournament_type: "freeplay",
        compat_version: null,
        pools: [],
        entry_pool: "entry",
        leaderboard_pool: "leaderboard",
      },
    ];

    expect(selectLatestSubmittedSeasonVersions(memberships, seasons)).toEqual([
      {
        seasonName: "test-season",
        seasonRef: "test-season:v1",
        displayName: "Test Season",
        selectedVersion: 1,
        canonicalVersion: 1,
      },
      {
        seasonName: "beta-cvc",
        seasonRef: "beta-cvc:v3",
        displayName: "Cogs vs Clips Freeplay",
        selectedVersion: 3,
        canonicalVersion: 7,
      },
    ]);
  });
});

describe("shouldShowSeasonVersionTag", () => {
  it("hides the version tag for canonical selections and shows it otherwise", () => {
    expect(
      shouldShowSeasonVersionTag({
        seasonName: "test-season",
        seasonRef: "test-season:v1",
        displayName: "Test Season",
        selectedVersion: 1,
        canonicalVersion: 1,
      }),
    ).toBe(false);

    expect(
      shouldShowSeasonVersionTag({
        seasonName: "beta-cvc",
        seasonRef: "beta-cvc:v3",
        displayName: "Cogs vs Clips Freeplay",
        selectedVersion: 3,
        canonicalVersion: 7,
      }),
    ).toBe(true);
  });
});
