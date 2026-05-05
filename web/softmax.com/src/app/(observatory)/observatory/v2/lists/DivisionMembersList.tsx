"use client";

import { TD } from "@observatory/components/Table";

import { ChampionBadge } from "../components/primitives";
import { ListPanel } from "../components/ListPanel";
import { formatDate, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionMembersList() {
  const { data } = useV2Explorer();
  const activeMemberships = data.leaguePolicyMemberships.filter(
    (membership) => membership.is_active,
  );

  return (
    <div className="space-y-4">
      <ListPanel
        title="League Policy Memberships"
        headers={["Policy Version", "League", "Division", "", "Period"]}
        items={activeMemberships}
        getKey={(membership) => membership.id}
        emptyMessage="No active league policy memberships yet."
        renderCells={(membership) => (
          <>
            <TD>
              <div className="font-medium">
                <a
                  href={`/observatory/policies/versions/${membership.policy_version.id}`}
                  className="text-[var(--accent-strong)] hover:underline"
                >
                  {membership.policy_version.label}
                </a>
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                {membership.policy_version.id}
              </div>
            </TD>
            <TD>{membership.league.name}</TD>
            <TD>{membership.division.name}</TD>
            <TD>{membership.is_champion && <ChampionBadge />}</TD>
            <TD>
              {formatDate(membership.start_time)} →{" "}
              {membership.end_time ? formatDate(membership.end_time) : "active"}
            </TD>
          </>
        )}
      />

      <ListPanel
        title="League Submissions"
        headers={["Policy Version", "League", "Status", "Created"]}
        items={data.submissions}
        getKey={(submission) => submission.id}
        emptyMessage="No league submissions yet."
        renderCells={(submission) => (
          <>
            <TD>
              <div className="font-medium">
                <a
                  href={`/observatory/policies/versions/${submission.policy_version.id}`}
                  className="text-[var(--accent-strong)] hover:underline"
                >
                  {submission.policy_version.label}
                </a>
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                {submission.id}
              </div>
            </TD>
            <TD>{submission.league.name}</TD>
            <TD>
              <StatusTag status={submission.status} />
            </TD>
            <TD>{formatDate(submission.created_at)}</TD>
          </>
        )}
      />
    </div>
  );
}
