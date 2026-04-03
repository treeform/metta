import type { MyMembershipDetail, SeasonSummary } from "@observatory/lib/api";

export type SelectedSeasonVersion = {
  seasonName: string;
  seasonRef: string;
  displayName: string;
  selectedVersion: number;
  canonicalVersion: number | null;
};

export function selectLatestSubmittedSeasonVersions(
  memberships: MyMembershipDetail[],
  seasons: SeasonSummary[],
): SelectedSeasonVersion[] {
  const seasonByName = new Map(seasons.map((season) => [season.name, season]));
  const latestVersionBySeason = new Map<string, number>();

  for (const membership of memberships) {
    const current = latestVersionBySeason.get(membership.season_name);
    if (current === undefined || membership.season_version > current) {
      latestVersionBySeason.set(
        membership.season_name,
        membership.season_version,
      );
    }
  }

  return [...latestVersionBySeason.entries()]
    .map(([seasonName, selectedVersion]) => {
      const season = seasonByName.get(seasonName);
      return {
        seasonName,
        seasonRef: `${seasonName}:v${selectedVersion}`,
        displayName: season?.display_name ?? seasonName,
        selectedVersion,
        canonicalVersion: season?.version ?? null,
      };
    })
    .sort((left, right) => {
      const leftIsCanonical =
        left.canonicalVersion !== null &&
        left.selectedVersion === left.canonicalVersion;
      const rightIsCanonical =
        right.canonicalVersion !== null &&
        right.selectedVersion === right.canonicalVersion;
      if (leftIsCanonical !== rightIsCanonical) {
        return leftIsCanonical ? -1 : 1;
      }
      if (left.selectedVersion !== right.selectedVersion) {
        return right.selectedVersion - left.selectedVersion;
      }
      return left.displayName.localeCompare(right.displayName);
    });
}

export function shouldShowSeasonVersionTag(season: SelectedSeasonVersion) {
  return (
    season.canonicalVersion === null ||
    season.selectedVersion !== season.canonicalVersion
  );
}
