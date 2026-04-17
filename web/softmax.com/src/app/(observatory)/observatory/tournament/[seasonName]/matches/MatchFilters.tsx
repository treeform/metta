"use client";
import { FC } from "react";

import { Select } from "@observatory/components/Select";
import type { PolicySummary } from "@observatory/lib/api";

import { formatPolicyDisplay } from "../utils";
import { useMatchFilter } from "./hooks";

export const MatchFilters: FC<{
  policies: PolicySummary[];
  poolNames?: string[];
  defaultPolicyVersionIds?: string[];
}> = ({ policies, poolNames, defaultPolicyVersionIds }) => {
  const [matchFilter, setMatchFilter] = useMatchFilter();

  const playerOptions = policies.map((p) => ({
    value: p.policy.id,
    label: formatPolicyDisplay(p),
  }));

  const poolOptions = (poolNames ?? []).map((name) => ({
    value: name,
    label: name,
  }));

  // Show effective filter in the Select: URL values if set, otherwise defaults
  const effectivePlayerIds =
    matchFilter.policy_version_ids.length > 0
      ? matchFilter.policy_version_ids
      : matchFilter.player_filter === "all"
        ? []
        : (defaultPolicyVersionIds ?? []);

  return (
    <div className="border-border-subtle mb-4 flex flex-wrap gap-4 border-b pb-4">
      {poolOptions.length > 0 && (
        <div className="min-w-[160px] flex-1">
          <div className="text-foreground-muted mb-1 text-xs">Pool</div>
          <Select
            isMulti
            options={poolOptions}
            value={poolOptions.filter((o) =>
              matchFilter.pool_names.includes(o.value),
            )}
            onChange={(selected) =>
              setMatchFilter((f) => ({
                ...f,
                pool_names: selected.map((s) => s.value),
                match_page: 0,
              }))
            }
            placeholder="All pools"
            isClearable
            instanceId="pool-select"
          />
        </div>
      )}
      <div className="min-w-[200px] flex-[2]">
        <div className="text-foreground-muted mb-1 text-xs">Players</div>
        <Select
          isMulti
          options={playerOptions}
          value={playerOptions.filter((o) =>
            effectivePlayerIds.includes(o.value),
          )}
          onChange={(selected) => {
            const ids = selected.map((s) => s.value);
            setMatchFilter((f) => ({
              ...f,
              policy_version_ids: ids,
              player_filter: ids.length === 0 ? "all" : null,
              match_page: 0,
            }));
          }}
          placeholder="All players"
          isClearable
          instanceId="player-select"
        />
      </div>
    </div>
  );
};
