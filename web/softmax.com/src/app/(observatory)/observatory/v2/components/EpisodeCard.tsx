"use client";

import type { KeyboardEvent } from "react";
import { useMemo } from "react";

import clsx from "clsx";

import {
  bitWorldReplayViewerUrl,
  normalizeReplayUrl,
} from "@observatory/components/ReplayViewer";
import type { V2EpisodeRequestRow } from "@observatory/lib/api";
import { coworldReplayRoute } from "@observatory/lib/routes";

import { useMineIds } from "../hooks/useMineIds";
import { formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { Chip, Eyebrow, StatusDot, toneForStatus } from "./primitives";

export function EpisodeCard({
  ep,
  index,
  showCreated = false,
  interactive = true,
  hideEyebrow = false,
}: {
  ep: V2EpisodeRequestRow;
  index?: number;
  showCreated?: boolean;
  interactive?: boolean;
  hideEyebrow?: boolean;
}) {
  const { setDetailView } = useV2Explorer();
  const mineIds = useMineIds();
  const replayHref = episodeReplayHref(ep);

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

  const rows = ep.participants
    .map((participant) => {
      const pvId = participant.policy_version_id;
      return {
        pvId,
        label: `${participant.policy_name}:v${participant.version}`,
        playerId: participant.player_id,
        playerName: participant.player_name,
        agents: agentCountsByIndex.get(participant.position) ?? 0,
        score: scoreByPv.get(pvId) ?? null,
        isMine: !!participant.player_id && mineIds.has(participant.player_id),
      };
    })
    .sort((a, b) => {
      if (a.score == null && b.score == null) return 0;
      if (a.score == null) return 1;
      if (b.score == null) return -1;
      return b.score - a.score;
    });

  const eyebrowParts: string[] = [];
  if (index != null) eyebrowParts.push(`Episode ${index + 1}`);
  eyebrowParts.push(`seed ${ep.seed ?? "—"}`);
  if (ep.mod_name) eyebrowParts.push(ep.mod_name);
  if (ep.env_config_name) eyebrowParts.push(ep.env_config_name);

  const body = (
    <>
      {!hideEyebrow && (
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="flex items-baseline gap-2">
            <Eyebrow>{eyebrowParts.join(" · ")}</Eyebrow>
            <span className="text-[11px] text-[var(--fg-muted)]">
              {formatDate(ep.created_at)}
            </span>
          </div>
          <Chip tone={toneForStatus(ep.status)}>
            <StatusDot status={ep.status} /> {ep.status}
          </Chip>
        </div>
      )}
      {rows.length > 0 ? (
        <div className="divide-y divide-[var(--border)]">
          {rows.map((r) => (
            <div
              key={r.pvId}
              className={clsx(
                "grid items-center gap-3 py-2 text-[12px]",
                r.isMine && "-mx-2 rounded-sm bg-[var(--accent-soft)] px-2",
              )}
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
                className="truncate text-[var(--accent-strong)] no-underline"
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
      {(showCreated && !hideEyebrow) || interactive ? (
        <div className="mt-3 flex items-center justify-between pt-3 text-[11px] text-[var(--fg-muted)]">
          <span>
            {showCreated && !hideEyebrow ? formatDate(ep.created_at) : " "}
          </span>
          {interactive ? (
            <span className="inline-flex items-center gap-2">
              {replayHref ? (
                <a
                  href={replayHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  className="inline-flex items-center gap-1.5 rounded-[3px] border border-[var(--border-strong)] px-4 py-2 text-[12.5px] font-semibold tracking-[0.04em] text-[var(--ink)] transition-colors hover:bg-[var(--surface-alt)]"
                >
                  Replay
                </a>
              ) : null}
              <span className="inline-flex items-center gap-1.5 rounded-[3px] border border-[var(--border-strong)] px-4 py-2 text-[12.5px] font-semibold tracking-[0.04em] text-[var(--ink)] transition-colors hover:bg-[var(--surface-alt)]">
                Inspect →
              </span>
            </span>
          ) : null}
        </div>
      ) : null}
    </>
  );

  if (!interactive) {
    return (
      <div className="w-full border-b border-[rgba(0,0,0,0.06)] py-4">
        {body}
      </div>
    );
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
      className={`w-full py-4 text-left${hideEyebrow ? "" : "border-b border-[rgba(0,0,0,0.06)]"}`}
    >
      {body}
    </div>
  );
}

export function episodeReplayHref(ep: V2EpisodeRequestRow): string | null {
  if (!ep.replay_url) return null;
  if (ep.coworld_id) return coworldReplayRoute(ep.coworld_id, ep.replay_url);
  if (
    ep.mod_name === "Among Them" ||
    ep.env_config_name?.startsWith("bitworld_")
  ) {
    return bitWorldReplayViewerUrl(ep.replay_url);
  }
  return normalizeReplayUrl(ep.replay_url);
}
