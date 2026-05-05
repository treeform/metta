"use client";

import { TD } from "@observatory/components/Table";

import { ListPanel } from "../components/ListPanel";
import { formatDate, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function SubmissionsList() {
  const { data, setActiveTab, setDetailView } = useV2Explorer();
  return (
    <ListPanel
      title="Submissions"
      headers={["League", "Policy", "Player", "Status", "Date"]}
      items={data.submissions}
      getKey={(sub) => sub.id}
      emptyMessage="No submissions yet."
      renderCells={(sub) => (
        <>
          <TD>
            <button
              type="button"
              className="font-medium text-[var(--accent-strong)] hover:underline"
              onClick={() => {
                setActiveTab("leagues");
                setDetailView({ type: "league", id: sub.league.id });
              }}
            >
              {sub.league.name}
            </button>
          </TD>
          <TD>
            <a
              href={`/observatory/policies/versions/${sub.policy_version.id}`}
              className="font-medium text-[var(--accent-strong)] hover:underline"
            >
              {sub.policy_version.label}
            </a>
          </TD>
          <TD>
            {sub.player ? (
              <button
                type="button"
                className="font-medium text-[var(--accent-strong)] hover:underline"
                onClick={() =>
                  setDetailView({ type: "player", id: sub.player!.id })
                }
              >
                {sub.player.name}
              </button>
            ) : (
              <span className="text-[var(--fg-muted)]">—</span>
            )}
          </TD>
          <TD>
            <StatusTag status={sub.status} />
          </TD>
          <TD>{formatDate(sub.created_at)}</TD>
        </>
      )}
    />
  );
}
