"use client";

import clsx from "clsx";
import { use, useEffect, useMemo, useState } from "react";

import type { RoundPublic } from "@observatory/lib/api";
import { AppContext } from "@observatory-app/AppContext";

import {
  Btn,
  Chip,
  DataTable,
  type DataTableColumn,
  StatusDot,
  toneForStatus,
} from "../components/primitives";
import { formatDate } from "../shared";
import { CreateRoundForm } from "../V2ExplorerRoundComponents";
import { useV2Explorer } from "../V2ExplorerContext";

type RoundFilter = "all" | "running" | "completed" | "failed";

const FILTERS: { key: RoundFilter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "running", label: "Running" },
  { key: "completed", label: "Completed" },
  { key: "failed", label: "Failed" },
];
const ROUNDS_PAGE_SIZE = 50;

export function RoundsTable({
  rounds,
  onOpenRound,
  hideBackend = false,
  emptyMessage = "No rounds match this filter.",
}: {
  rounds: RoundPublic[];
  onOpenRound: (round: RoundPublic) => void;
  hideBackend?: boolean;
  emptyMessage?: string;
}) {
  const cols: DataTableColumn<RoundPublic>[] = [
    {
      label: "Round",
      w: "0.9fr",
      render: (r) => (
        <span className="text-[18px] text-[var(--ink)]">#{r.round_number}</span>
      ),
    },
    {
      label: "League",
      w: "1fr",
      render: (r) => (
        <span className="text-[13px]">{r.division.league.name}</span>
      ),
    },
    {
      label: "Division",
      w: "0.9fr",
      render: (r) => <span className="text-[13px]">{r.division.name}</span>,
    },
  ];

  if (!hideBackend) {
    cols.push({
      label: "Backend",
      w: "0.8fr",
      render: (r) => (
        <span
          className="text-[12px] text-[var(--fg-muted)]"
          style={{ fontFamily: "var(--font-mono)" }}
        >
          {r.execution_backend}
        </span>
      ),
    });
  }

  cols.push(
    {
      label: "Status",
      w: "0.9fr",
      render: (r) => (
        <Chip tone={toneForStatus(r.status)}>
          <StatusDot status={r.status} /> {r.status}
        </Chip>
      ),
    },
    {
      label: "Created",
      w: "1.2fr",
      render: (r) => (
        <span className="text-[12px] text-[var(--fg-muted)]">
          {formatDate(r.created_at)}
        </span>
      ),
    },
    {
      label: "",
      w: "0.5fr",
      align: "right",
      render: () => <span className="link-ink text-[11.5px]">Open →</span>,
    },
  );

  return (
    <DataTable<RoundPublic>
      cols={cols}
      rows={rounds}
      getKey={(r) => r.id}
      onRowClick={onOpenRound}
      emptyMessage={emptyMessage}
    />
  );
}

export function RoundsList() {
  const { isSoftmaxTeamMember } = use(AppContext);
  const {
    data,
    refreshData,
    setDetailView,
    roundsHasMore,
    loadingMoreRounds,
    loadMoreRounds,
  } = useV2Explorer();
  const [filter, setFilter] = useState<RoundFilter>("all");
  const [createOpen, setCreateOpen] = useState(false);
  const [visibleCount, setVisibleCount] = useState(ROUNDS_PAGE_SIZE);

  const filtered = useMemo(() => {
    if (filter === "all") return data.rounds;
    return data.rounds.filter((r) => r.status === filter);
  }, [data.rounds, filter]);
  const visibleRounds = filtered.slice(0, visibleCount);
  const canRevealLoadedRounds = visibleCount < filtered.length;
  const canLoadMoreRounds = canRevealLoadedRounds || roundsHasMore;
  const matchesFilter = (round: RoundPublic) =>
    filter === "all" || round.status === filter;

  useEffect(() => {
    setVisibleCount(ROUNDS_PAGE_SIZE);
  }, [filter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex gap-1 text-[11px]">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilter(f.key)}
              className={clsx(
                "rounded-[3px] px-2.5 py-1 tracking-[0.04em]",
                filter === f.key
                  ? "bg-[var(--ink)] font-semibold text-[var(--cta-foreground)]"
                  : "text-[var(--fg-muted)] hover:bg-[var(--surface-alt)]",
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
        {isSoftmaxTeamMember ? (
          <Btn
            tone="secondary"
            size="sm"
            onClick={() => setCreateOpen((v) => !v)}
          >
            {createOpen ? "× Cancel" : "+ Create round"}
          </Btn>
        ) : null}
      </div>

      {isSoftmaxTeamMember && createOpen ? (
        <div className="card p-5">
          <CreateRoundForm
            data={data}
            onDone={() => {
              void refreshData();
              setCreateOpen(false);
            }}
          />
        </div>
      ) : null}

      <RoundsTable
        rounds={visibleRounds}
        onOpenRound={(r) => setDetailView({ type: "round", id: r.id })}
      />

      {canLoadMoreRounds && (
        <div className="flex justify-center pt-2">
          <Btn
            tone="secondary"
            size="sm"
            onClick={() => {
              if (canRevealLoadedRounds) {
                setVisibleCount((n) => n + ROUNDS_PAGE_SIZE);
                return;
              }
              void (async () => {
                const entries = await loadMoreRounds();
                if (entries.some(matchesFilter)) {
                  setVisibleCount((n) => n + ROUNDS_PAGE_SIZE);
                }
              })();
            }}
            disabled={loadingMoreRounds}
          >
            {loadingMoreRounds ? "Loading rounds..." : "Load more rounds"}
          </Btn>
        </div>
      )}
    </div>
  );
}
