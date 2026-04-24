"use client";

import type { KeyboardEvent } from "react";
import { useMemo } from "react";

import type { V2EpisodeRequestRow } from "@observatory/lib/api";

import { formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { Chip, Eyebrow, StatusDot, toneForStatus } from "./primitives";

export function EpisodeCard({
  ep,
  index,
  showCreated = false,
  interactive = true,
}: {
  ep: V2EpisodeRequestRow;
  index?: number;
  showCreated?: boolean;
  interactive?: boolean;
}) {
  const { data, setDetailView } = useV2Explorer();

  const policyVersionsById = useMemo(() => {
    const map = new Map<string, (typeof data.policyVersions)[number]>();
    for (const pv of data.policyVersions) map.set(pv.policy_version_id, pv);
    return map;
  }, [data.policyVersions]);

  const agentCountsByIndex = useMemo(() => {
    const counts = new Map<number, number>();
    for (const idx of ep.assignments) {
      counts.set(idx, (counts.get(idx) ?? 0) + 1);
    }
    return counts;
  }, [ep.assignments]);

  const scoreByPv = useMemo(() => {
    const map = new Map<string, number>();
    for (const s of ep.scores) map.set(s.policy_version_id, s.score);
    return map;
  }, [ep.scores]);

  const rows = ep.policy_version_ids
    .map((pvId, policyIdx) => {
      const pv = policyVersionsById.get(pvId);
      return {
        pvId,
        label: pv ? `${pv.policy_name}:v${pv.version}` : pvId.slice(0, 12),
        playerId: pv?.player_id ?? null,
        playerName: pv?.player_name ?? null,
        agents: agentCountsByIndex.get(policyIdx) ?? 0,
        score: scoreByPv.get(pvId) ?? null,
      };
    })
    .sort((a, b) => {
      if (a.score == null && b.score == null) return 0;
      if (a.score == null) return 1;
      if (b.score == null) return -1;
      return b.score - a.score;
    });

  const eyebrowParts: string[] = [];
  eyebrowParts.push(index != null ? `Episode ${index + 1}` : "Episode");
  eyebrowParts.push(`seed ${ep.seed ?? "—"}`);
  eyebrowParts.push(ep.mod_name);
  if (ep.env_config_name) eyebrowParts.push(ep.env_config_name);

  const body = (
    <>
      <div className="mb-3 flex items-center justify-between gap-3">
        <Eyebrow>{eyebrowParts.join(" · ")}</Eyebrow>
        <Chip tone={toneForStatus(ep.status)}>
          <StatusDot status={ep.status} /> {ep.status}
        </Chip>
      </div>
      {rows.length > 0 ? (
        <div className="divide-y divide-[var(--border)]">
          {rows.map((r) => (
            <div
              key={r.pvId}
              className="grid items-center gap-3 py-2 text-[12px]"
              style={{ gridTemplateColumns: "1fr 1.2fr auto auto" }}
            >
              {r.playerName && r.playerId ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setDetailView({ type: "player", id: r.playerId! });
                  }}
                  className="truncate text-left text-[13px] font-semibold text-[var(--ink)] hover:underline"
                >
                  {r.playerName}
                </button>
              ) : (
                <span className="text-[var(--fg-muted)]">—</span>
              )}
              <a
                href={`/observatory/policies/versions/${r.pvId}`}
                onClick={(e) => e.stopPropagation()}
                className="truncate text-[var(--ink)] hover:underline"
                style={{ fontFamily: "var(--font-mono)" }}
                title={r.label}
              >
                {r.label}
              </a>
              <span className="text-[11px] text-[var(--fg-muted)]">
                {r.agents} agent{r.agents === 1 ? "" : "s"}
              </span>
              <span className="num w-[64px] text-right text-[13px] text-[var(--ink)]">
                {r.score != null ? r.score.toFixed(4) : "—"}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="py-2 text-[12px] text-[var(--fg-muted)] italic">
          No participants recorded.
        </div>
      )}
      {showCreated || interactive ? (
        <div className="mt-3 flex items-center justify-between border-t border-[var(--border)] pt-3 text-[11px] text-[var(--fg-muted)]">
          <span>{showCreated ? formatDate(ep.created_at) : " "}</span>
          {interactive ? <span className="link-ink">Inspect →</span> : null}
        </div>
      ) : null}
    </>
  );

  if (!interactive) {
    return <div className="match w-full p-4">{body}</div>;
  }

  const inspectEpisode = () =>
    setDetailView({ type: "episode-request", id: ep.id });
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      inspectEpisode();
    }
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={inspectEpisode}
      onKeyDown={onKeyDown}
      className="match w-full p-4 text-left transition-colors hover:border-[var(--border-strong)]"
    >
      {body}
    </div>
  );
}
