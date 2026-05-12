"use client";

import clsx from "clsx";
import { useMemo, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { V2EpisodeRequestRow } from "@observatory/lib/api";

import { formatDate, SectionHeader, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type StatusFilter = "all" | "pending" | "running" | "completed" | "failed";
type OwnerFilter = "all" | "mine";

function humanize(raw: string): string {
  return raw.replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0;
  const idx = (p / 100) * (sorted.length - 1);
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}

type EnvSummary = {
  key: string;
  modName: string;
  modId: string | null;
  count: number;
  running: number;
  completed: number;
  failed: number;
  p25: number;
  p50: number;
  p75: number;
  hasScores: boolean;
};

const STATUS_TABS: { key: StatusFilter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "pending", label: "Pending" },
  { key: "running", label: "Running" },
  { key: "completed", label: "Completed" },
  { key: "failed", label: "Failed" },
];

function episodeGroupKey(ep: V2EpisodeRequestRow): string {
  return ep.coworld_id ?? ep.mod_id ?? ep.env_config_id ?? ep.id;
}

function episodeGroupName(ep: V2EpisodeRequestRow): string {
  return ep.mod_name ?? ep.env_config_name ?? "Coworld";
}

export function EpisodeRequestsList() {
  const { data, setDetailView, selectedPlayer } = useV2Explorer();
  const [selectedEnv, setSelectedEnv] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [ownerFilter, setOwnerFilter] = useState<OwnerFilter>("all");
  const [search, setSearch] = useState("");

  const envSummaries = useMemo(() => {
    const grouped = new Map<string, typeof data.episodeRequests>();
    for (const ep of data.episodeRequests) {
      const key = episodeGroupKey(ep);
      const list = grouped.get(key) ?? [];
      list.push(ep);
      grouped.set(key, list);
    }

    const summaries: EnvSummary[] = [];
    for (const [key, eps] of grouped) {
      const first = eps[0];
      const allScores = eps
        .flatMap((ep) => ep.scores.map((s) => s.score))
        .sort((a, b) => a - b);

      summaries.push({
        key,
        modName: episodeGroupName(first),
        modId: first.mod_id ?? null,
        count: eps.length,
        running: eps.filter((e) => e.status === "running").length,
        completed: eps.filter((e) => e.status === "completed").length,
        failed: eps.filter((e) => e.status === "failed").length,
        p25: percentile(allScores, 25),
        p50: percentile(allScores, 50),
        p75: percentile(allScores, 75),
        hasScores: allScores.length > 0,
      });
    }

    return summaries.sort((a, b) => b.count - a.count);
  }, [data.episodeRequests]);

  const uniqueExperiences = [...envSummaries].sort((a, b) =>
    a.modName.localeCompare(b.modName),
  );

  const filteredEpisodes = useMemo(() => {
    let eps = data.episodeRequests;

    if (selectedEnv) {
      eps = eps.filter((ep) => episodeGroupKey(ep) === selectedEnv);
    }

    if (statusFilter !== "all") {
      eps = eps.filter((ep) => ep.status === statusFilter);
    }

    if (ownerFilter === "mine" && selectedPlayer) {
      eps = eps.filter(
        (ep) =>
          ep.requester_user_id === selectedPlayer.user_id ||
          ep.participants.some((p) => p.player_id === selectedPlayer.id),
      );
    }

    if (search.trim()) {
      const q = search.trim().toLowerCase();
      eps = eps.filter((ep) => {
        const playerNames = ep.participants
          .map((p) => p.player_name ?? p.policy_name)
          .join(" ")
          .toLowerCase();
        return (
          playerNames.includes(q) ||
          episodeGroupName(ep).toLowerCase().includes(q) ||
          (ep.seed != null && String(ep.seed).includes(q))
        );
      });
    }

    return eps;
  }, [
    data.episodeRequests,
    selectedEnv,
    statusFilter,
    ownerFilter,
    selectedPlayer,
    search,
  ]);

  const selectedSummary = selectedEnv
    ? envSummaries.find((s) => s.key === selectedEnv)
    : null;

  return (
    <div className="space-y-5">
      {envSummaries.length > 1 && (
        <div className="space-y-2">
          <SectionHeader>Experiences Tested</SectionHeader>
          <div
            className="grid gap-2"
            style={{
              gridTemplateColumns: `repeat(${Math.min(envSummaries.length, 3)}, 1fr)`,
            }}
          >
            {envSummaries.map((env) => {
              const isSelected = selectedEnv === env.key;
              return (
                <button
                  key={env.key}
                  type="button"
                  onClick={() => setSelectedEnv(isSelected ? null : env.key)}
                  className={clsx(
                    "rounded-[4px] border bg-[var(--surface)] px-3 py-2.5 text-left transition-colors focus-visible:outline-none",
                    isSelected
                      ? "border-l-2 border-[var(--border)] border-l-[var(--accent-strong)]"
                      : "border-[var(--border)] hover:border-[var(--border-strong)]",
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="truncate text-[13px] font-semibold text-[var(--ink)]">
                      {humanize(env.modName)}
                    </div>
                    <span className="shrink-0 text-[11px] text-[var(--fg-muted)] tabular-nums">
                      {env.count} ep{env.count === 1 ? "" : "s"}
                    </span>
                  </div>
                  {env.hasScores && (
                    <div className="mt-1.5 flex gap-3 text-[11px] text-[var(--fg-muted)] tabular-nums">
                      <span>
                        p25{" "}
                        <span className="text-[var(--ink)]">
                          {env.p25.toFixed(2)}
                        </span>
                      </span>
                      <span>
                        p50{" "}
                        <span className="font-semibold text-[var(--ink)]">
                          {env.p50.toFixed(2)}
                        </span>
                      </span>
                      <span>
                        p75{" "}
                        <span className="text-[var(--ink)]">
                          {env.p75.toFixed(2)}
                        </span>
                      </span>
                    </div>
                  )}
                  <div className="mt-1 flex gap-2 text-[10px]">
                    {env.completed > 0 && (
                      <span className="text-[var(--ok)]">
                        {env.completed} done
                      </span>
                    )}
                    {env.running > 0 && (
                      <span className="text-[var(--info)]">
                        {env.running} running
                      </span>
                    )}
                    {env.failed > 0 && (
                      <span className="text-[var(--err)]">
                        {env.failed} failed
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Status filter tabs */}
      <div className="flex items-center gap-1 border-b border-[var(--border)]">
        {STATUS_TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setStatusFilter(tab.key)}
            className={clsx(
              "px-3 py-2 text-[12px] font-medium transition-colors",
              statusFilter === tab.key
                ? "border-b-2 border-[var(--ink)] text-[var(--ink)]"
                : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Owner filter + Search */}
      <div className="flex items-center gap-3">
        <select
          value={selectedEnv ?? "all"}
          onChange={(e) =>
            setSelectedEnv(e.target.value === "all" ? null : e.target.value)
          }
          className="rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-[12px] focus:border-[var(--accent-strong)] focus:outline-none"
        >
          <option value="all">All experiences</option>
          {uniqueExperiences.map((env) => (
            <option key={env.key} value={env.key}>
              {env.modName}
            </option>
          ))}
        </select>

        <select
          value={ownerFilter}
          onChange={(e) => setOwnerFilter(e.target.value as OwnerFilter)}
          className="rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-[12px] focus:border-[var(--accent-strong)] focus:outline-none"
        >
          <option value="all">All players</option>
          <option value="mine">Selected player</option>
        </select>

        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search policy, experience, or seed..."
          className="flex-1 rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-[12px] placeholder:text-[var(--fg-muted)] focus:border-[var(--accent-strong)] focus:outline-none"
        />

        {(selectedEnv ||
          statusFilter !== "all" ||
          ownerFilter !== "all" ||
          search) && (
          <button
            type="button"
            onClick={() => {
              setSelectedEnv(null);
              setStatusFilter("all");
              setOwnerFilter("all");
              setSearch("");
            }}
            className="text-[11px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
          >
            Clear filters
          </button>
        )}
      </div>

      {/* Count display */}
      {selectedSummary && (
        <div className="text-[12px] text-[var(--fg-muted)]">
          Showing {filteredEpisodes.length} of {data.episodeRequests.length}{" "}
          episode{filteredEpisodes.length === 1 ? "" : "s"} in{" "}
          <span className="font-semibold text-[var(--ink)]">
            {humanize(selectedSummary.modName)}
          </span>
        </div>
      )}
      {!selectedSummary &&
        filteredEpisodes.length !== data.episodeRequests.length && (
          <div className="text-[12px] text-[var(--fg-muted)]">
            Showing {filteredEpisodes.length} of {data.episodeRequests.length}
          </div>
        )}

      {/* Table view */}
      {filteredEpisodes.length === 0 ? (
        <div className="rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          {data.episodeRequests.length === 0
            ? "No episodes yet. Request an experience above to get started."
            : "No episodes match the current filters."}
        </div>
      ) : (
        <Table theme="ink">
          <TableHeader>
            <TH>Status</TH>
            <TH>Experience</TH>
            <TH>Seed</TH>
            <TH>Players</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {filteredEpisodes.map((ep) => {
              const gameName = episodeGroupName(ep);
              const uniquePlayers = ep.participants.reduce(
                (acc, p) => {
                  if (
                    p.player_name &&
                    p.player_id &&
                    !acc.seen.has(p.player_id)
                  ) {
                    acc.seen.add(p.player_id);
                    acc.items.push(p);
                  }
                  return acc;
                },
                {
                  seen: new Set<string>(),
                  items: [] as typeof ep.participants,
                },
              ).items;
              return (
                <TR
                  key={ep.id}
                  onClick={() =>
                    setDetailView({ type: "episode-request", id: ep.id })
                  }
                  className="cursor-pointer hover:bg-[var(--surface-alt)]"
                >
                  <TD>
                    <StatusTag status={ep.status} />
                  </TD>
                  <TD>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedEnv(episodeGroupKey(ep));
                      }}
                      className="text-[12px] text-[var(--accent-strong)] hover:underline"
                    >
                      {gameName}
                    </button>
                  </TD>
                  <TD>
                    <span className="text-[12px] tabular-nums">
                      {ep.seed ?? "—"}
                    </span>
                  </TD>
                  <TD>
                    <span className="flex flex-wrap gap-x-1 text-[12px]">
                      {uniquePlayers.length > 0
                        ? uniquePlayers.map((p, i) => (
                            <span key={p.player_id}>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setDetailView({
                                    type: "player",
                                    id: p.player_id!,
                                  });
                                }}
                                className="text-[var(--accent-strong)] hover:underline"
                              >
                                {p.player_name}
                              </button>
                              {i < uniquePlayers.length - 1 && ", "}
                            </span>
                          ))
                        : `${ep.participants.length} policies`}
                    </span>
                  </TD>
                  <TD>
                    <span className="text-[12px] text-[var(--fg-muted)]">
                      {formatDate(ep.created_at)}
                    </span>
                  </TD>
                </TR>
              );
            })}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
