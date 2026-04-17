import { FC } from "react";

import { Card } from "@observatory/components/Card";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { ASSAY_STATUS_COLORS } from "@observatory/lib/assay";
import { assayRunRoute } from "@observatory/lib/routes";
import { formatDate } from "@observatory/utils/datetime";

import { RequestAssayRunButton } from "./RequestAssayRunButton";

export const PolicyVersionAssayCard: FC<{
  policyVersionId: string;
  policyUserId: string;
}> = async ({ policyVersionId, policyUserId }) => {
  const repo = await getRepo();

  let runs;
  let isOwner = false;
  try {
    runs = await repo.getAssayRuns(policyVersionId);
    try {
      const whoami = await repo.whoami();
      isOwner = whoami.owner_user_id === policyUserId;
    } catch {
      // Ownership check failed, default to not showing button
    }
  } catch {
    return (
      <Card title="Assay Runs">
        <div className="text-foreground-muted text-sm">
          Unable to load assay runs. Try refreshing the page.
        </div>
      </Card>
    );
  }

  const hasPendingRun = runs.some((r) => r.status === "pending");

  return (
    <Card title="Assay Runs">
      <ServerDebugDrain />
      {isOwner && (
        <div className="mb-4">
          <RequestAssayRunButton
            policyVersionId={policyVersionId}
            hasPendingRun={hasPendingRun}
          />
        </div>
      )}
      {runs.length === 0 ? (
        <div className="text-foreground-muted text-sm">
          No assay runs found for this policy version.
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TH>Status</TH>
            <TH>Name</TH>
            <TH>Jobs</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {runs.map((run) => (
              <TR key={run.id}>
                <TD>
                  <span className={ASSAY_STATUS_COLORS[run.status] ?? ""}>
                    {run.status}
                  </span>
                </TD>
                <TD>
                  <StyledLink href={assayRunRoute(run.id)}>
                    {run.name || run.id.slice(0, 8) + "…"}
                  </StyledLink>
                </TD>
                <TD>
                  {run.completed_jobs}/{run.total_jobs}
                  {run.failed_jobs > 0 && (
                    <span className="text-ink-terracotta ml-1">
                      ({run.failed_jobs} failed)
                    </span>
                  )}
                </TD>
                <TD className="text-foreground-muted">
                  {formatDate(run.created_at)}
                </TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
};
