import { FC } from "react";

import { Card } from "@observatory/components/Card";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";

import { MembershipHistoryTable } from "./MembershipHistoryTable";

export const PolicyVersionTournamentMembershipsCard: FC<{
  policyVersionId: string;
}> = async ({ policyVersionId }) => {
  const repo = await getRepo();
  const memberships = await repo.getPolicyMemberships(policyVersionId);

  return (
    <Card title="Season Pool History">
      <ServerDebugDrain />
      {memberships.length === 0 ? (
        <div className="text-foreground-muted text-sm">
          No season pool history found for this policy version.
        </div>
      ) : (
        <MembershipHistoryTable memberships={memberships} />
      )}
    </Card>
  );
};
