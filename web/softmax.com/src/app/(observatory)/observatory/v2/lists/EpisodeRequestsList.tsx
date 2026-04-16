"use client";

import { TD } from "@observatory/components/Table";

import { ListPanel } from "../components/ListPanel";
import {
  formatDate,
  formatOptional,
  ICONS,
  IconLabel,
  StatusTag,
} from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function EpisodeRequestsList() {
  const { data } = useV2Explorer();
  return (
    <div className="space-y-4">
      <ListPanel
        title="Experience Requests"
        headers={["Request", "Mod", "Status", "Policies / Jobs / Episodes"]}
        items={data.episodeRequests}
        getKey={(request) => request.id}
        emptyMessage="No experience requests yet."
        renderCells={(request) => (
          <>
            <TD>
              <div className="font-medium">
                <IconLabel icon={ICONS.episode}>{request.id}</IconLabel>
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                seed {formatOptional(request.seed)}
              </div>
            </TD>
            <TD>{request.mod_name}</TD>
            <TD>
              <StatusTag status={request.status} />
            </TD>
            <TD className="text-xs">
              <div>{request.policy_version_ids.length} policies</div>
              <div>{request.job_id ? "1 job" : "no job"}</div>
              <div>{request.episode_id ? "1 episode" : "no episode"}</div>
            </TD>
          </>
        )}
      />
      <ListPanel
        title="Available Policy Versions"
        headers={["Policy Version", "Player", "Created"]}
        items={data.policyVersions}
        getKey={(pv) => pv.policy_version_id}
        emptyMessage="No policy versions were returned from the backend."
        renderCells={(policyVersion) => (
          <>
            <TD>
              <div className="font-medium">
                {policyVersion.policy_name}:v{policyVersion.version}
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                {policyVersion.policy_version_id}
              </div>
            </TD>
            <TD>
              {formatOptional(
                policyVersion.player_name ?? policyVersion.player_id,
              )}
            </TD>
            <TD>{formatDate(policyVersion.created_at)}</TD>
          </>
        )}
      />
    </div>
  );
}
