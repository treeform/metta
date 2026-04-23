"use client";

import { useMemo } from "react";

import type { DivisionPublic } from "@observatory/lib/api";

import { DataTable, Medal } from "../components/primitives";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionsList() {
  const { data, setDetailView } = useV2Explorer();

  const memberCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const m of data.leaguePolicyMemberships) {
      if (!m.is_active) continue;
      counts[m.division.id] = (counts[m.division.id] ?? 0) + 1;
    }
    return counts;
  }, [data.leaguePolicyMemberships]);

  const roundCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of data.rounds)
      counts[r.division.id] = (counts[r.division.id] ?? 0) + 1;
    return counts;
  }, [data.rounds]);

  return (
    <DataTable<DivisionPublic>
      cols={[
        {
          label: "Division",
          w: "1.2fr",
          render: (d) => (
            <div className="flex items-center gap-2.5">
              <Medal rank={d.level} />
              <div>
                <div className="text-[15px] font-semibold text-[var(--ink)]">
                  {d.name}
                </div>
                <div className="text-[11px] text-[var(--fg-muted)]">
                  Level {d.level}
                </div>
              </div>
            </div>
          ),
        },
        {
          label: "League",
          w: "1fr",
          render: (d) => <span className="text-[13px]">{d.league.name}</span>,
        },
        {
          label: "Members",
          w: "0.7fr",
          render: (d) => {
            const n = memberCounts[d.id] ?? 0;
            return n > 0 ? (
              <span className="font-semibold text-[var(--ink)]">{n}</span>
            ) : (
              <span className="text-[12px] text-[var(--fg-subtle)] italic">
                empty
              </span>
            );
          },
        },
        {
          label: "Rounds",
          w: "0.7fr",
          render: (d) => (
            <span className="text-[13px]">{roundCounts[d.id] ?? 0}</span>
          ),
        },
        {
          label: "",
          w: "0.5fr",
          align: "right",
          render: () => <span className="link-ink text-[11.5px]">View →</span>,
        },
      ]}
      rows={data.divisions}
      getKey={(d) => d.id}
      onRowClick={(d) => setDetailView({ type: "division", id: d.id })}
      emptyMessage="No divisions yet."
    />
  );
}
