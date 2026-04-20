import { FC } from "react";

import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { PolicySummary } from "@observatory/lib/api";
import { policyVersionRoute } from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { formatPolicyDisplay } from "../utils";

export type EntryPoolEntry = {
  policy: PolicySummary;
  enteredAt: string;
};

export const EntryPoolSection: FC<{
  entryPoolName: string;
  entries: EntryPoolEntry[];
}> = ({ entryPoolName, entries }) => {
  if (entries.length === 0) {
    return null;
  }

  return (
    <details className="group">
      <summary className="text-foreground-muted hover:text-foreground cursor-pointer text-sm font-medium transition-colors select-none">
        Entry pool ({entries.length})
      </summary>
      <div className="border-border mt-3 rounded-lg border p-4">
        <div className="text-foreground-muted mb-3 text-xs">
          Policies submitted to the{" "}
          <code className="bg-muted rounded px-1">{entryPoolName}</code> pool.
        </div>
        <Table>
          <TableHeader>
            <TR>
              <TH>Entrants</TH>
              <TH>Entered</TH>
            </TR>
          </TableHeader>
          <TableBody>
            {entries.map((entry) => (
              <TR key={entry.policy.policy.id}>
                <TD>
                  <StyledLink href={policyVersionRoute(entry.policy.policy.id)}>
                    {formatPolicyDisplay(entry.policy)}
                  </StyledLink>
                </TD>
                <TD title={entry.enteredAt}>
                  {formatRelativeTime(entry.enteredAt)}
                </TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </div>
    </details>
  );
};
