import "server-only";

import { getRepo } from "@observatory/lib/repo/server";

const PAGE_SIZE = 100;

export async function resolveLatestSubmittedSeason(): Promise<string | null> {
  const repo = await getRepo();
  const membershipsByVersion = await repo.getMyMemberships();
  const submittedVersionIds = new Set(Object.keys(membershipsByVersion));

  if (submittedVersionIds.size === 0) {
    return null;
  }

  let offset = 0;
  while (true) {
    const response = await repo.getPolicyVersions({
      mine: true,
      limit: PAGE_SIZE,
      offset,
    });
    const latestSubmittedVersion = response.entries.find((entry) =>
      submittedVersionIds.has(entry.id),
    );

    if (latestSubmittedVersion) {
      const visibleSeasonNames =
        membershipsByVersion[latestSubmittedVersion.id] ?? [];
      const memberships = await repo.getPolicyMemberships(
        latestSubmittedVersion.id,
      );
      const latestSubmittedMembership = memberships
        .filter(
          (membership) =>
            membership.action === "add" &&
            visibleSeasonNames.includes(membership.season_name),
        )
        .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];

      return (
        latestSubmittedMembership?.season_name ?? visibleSeasonNames[0] ?? null
      );
    }

    offset += response.entries.length;
    if (offset >= response.total_count || response.entries.length === 0) {
      return null;
    }
  }
}
