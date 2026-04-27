"use client";

import clsx from "clsx";
import { useMemo, useState } from "react";

import type {
  LeaderboardEntryPublic,
  LeaguePolicyMembershipPublic,
  PlayerResponse,
} from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "../hooks/useAsync";
import { useV2Explorer } from "../V2ExplorerContext";

const WINDOW_RADIUS = 3;

function divisionColor(name: string): string {
  const lower = name.toLowerCase();
  if (lower.includes("bronze")) return "var(--bronze, #8B5E3C)";
  if (lower.includes("silver")) return "var(--silver, #6B7280)";
  if (lower.includes("gold")) return "var(--gold, #A67C00)";
  return "var(--fg-muted)";
}

function useActiveDivisionLeaderboard(divisionId: string | null) {
  return useAsync<LeaderboardEntryPublic[]>(async () => {
    if (!divisionId) return [];
    return apiGet<LeaderboardEntryPublic[]>(
      `/v2/divisions/${divisionId}/leaderboard?include_recent_rounds=1`,
    );
  }, [divisionId]);
}

function Avatar({ name }: { name: string }) {
  const initials = name
    .split(/[\s_-]+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
  return (
    <div
      style={{
        width: 40,
        height: 40,
        borderRadius: "50%",
        background: "var(--ink)",
        color: "#fff",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 14,
        fontWeight: 700,
        flexShrink: 0,
      }}
    >
      {initials}
    </div>
  );
}

function IconComment() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function IconRepost() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <path d="M17 1l4 4-4 4" />
      <path d="M3 11V9a4 4 0 0 1 4-4h14" />
      <path d="M7 23l-4-4 4-4" />
      <path d="M21 13v2a4 4 0 0 1-4 4H3" />
    </svg>
  );
}

function IconHeart() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78L12 21.23l8.84-8.84a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  );
}

function IconBookmark() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" />
    </svg>
  );
}

const lbHeader: React.CSSProperties = {
  display: "flex",
  alignItems: "baseline",
  padding: "0 0 4px",
  gap: 14,
  fontSize: 11,
  fontWeight: 500,
  textTransform: "uppercase" as const,
  letterSpacing: "0.05em",
  color: "var(--fg-muted)",
  borderBottom: "1px solid var(--fg)",
  marginBottom: 2,
};

const lbRow: React.CSSProperties = {
  display: "flex",
  alignItems: "baseline",
  padding: "5px 0",
  gap: 14,
  fontSize: 14,
};

const lbRank: React.CSSProperties = {
  width: 24,
  textAlign: "right",
  fontSize: 13,
  color: "var(--fg-muted)",
  flexShrink: 0,
  fontVariantNumeric: "tabular-nums",
};

const lbName: React.CSSProperties = {
  flex: 1,
  minWidth: 0,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  color: "var(--fg)",
};

const lbScore: React.CSSProperties = {
  flexShrink: 0,
  fontVariantNumeric: "tabular-nums",
  color: "var(--fg)",
};

function LeaderboardTable({
  entries,
  playerId,
  onRoundClick,
}: {
  entries: LeaderboardEntryPublic[];
  playerId: string;
  onRoundClick: (roundId: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  const playerIndex = entries.findIndex((e) => e.player_id === playerId);
  const windowStart = Math.max(0, playerIndex - WINDOW_RADIUS);
  const windowEnd = Math.min(entries.length, playerIndex + WINDOW_RADIUS + 1);
  const preview = entries.slice(windowStart, windowEnd);

  const visible = expanded ? entries : preview;
  const canExpand = entries.length > preview.length;

  return (
    <div style={{ marginTop: 12, padding: "16px 28px" }}>
      <div style={lbHeader}>
        <span style={{ ...lbRank, fontSize: 11 }}>#</span>
        <span style={{ ...lbName, fontSize: 11 }}>Policy</span>
        <span style={{ ...lbScore, fontSize: 11 }}>Score</span>
      </div>
      {visible.map((entry, i) => {
        const rank = expanded ? i + 1 : windowStart + i + 1;
        const isMine = entry.player_id === playerId;
        const policyName = entry.policy_label?.replace(/:v\d+$/, "") ?? "—";
        const versionMatch = entry.policy_label?.match(/:v(\d+)$/);
        return (
          <div
            key={entry.policy_version_id ?? `row-${rank}`}
            style={{
              ...lbRow,
              fontWeight: isMine ? 700 : undefined,
              borderBottom:
                i < visible.length - 1
                  ? "1px solid rgba(0, 0, 0, 0.06)"
                  : undefined,
            }}
          >
            <span style={lbRank}>{rank}</span>
            <span style={lbName}>
              <span style={{ fontFamily: "var(--font-serif)" }}>
                {policyName}
              </span>
              {versionMatch && (
                <span
                  style={{
                    fontSize: 12,
                    color: "var(--fg-muted)",
                    fontWeight: 400,
                    marginLeft: 4,
                  }}
                >
                  v{versionMatch[1]}
                </span>
              )}
            </span>
            <span style={lbScore}>
              {entry.recent_rounds?.[0]?.id ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRoundClick(entry.recent_rounds![0].id);
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                  }}
                >
                  {entry.avg_score.toFixed(2)}
                </button>
              ) : (
                entry.avg_score.toFixed(2)
              )}
            </span>
          </div>
        );
      })}
      {canExpand && (
        <div style={{ textAlign: "center", marginTop: 4 }}>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setExpanded((v) => !v);
            }}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 4,
              background: "none",
              border: "none",
              cursor: "pointer",
              fontSize: 13,
              color: "var(--fg-muted)",
              padding: "4px 0",
              outline: "none",
            }}
          >
            {expanded ? (
              <>
                Show less{" "}
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                >
                  <path d="M18 15l-6-6-6 6" />
                </svg>
              </>
            ) : (
              <>
                Show all {entries.length}{" "}
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                >
                  <path d="M6 9l6 6 6-6" />
                </svg>
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}

export function TheMoment({
  player,
  memberships,
}: {
  player: PlayerResponse;
  memberships: LeaguePolicyMembershipPublic[];
}) {
  const { setDetailView, setActiveTab } = useV2Explorer();

  const activeMembership = useMemo(
    () => memberships.find((m) => m.is_active && m.player?.id === player.id),
    [memberships, player.id],
  );

  const leaderboard = useActiveDivisionLeaderboard(
    activeMembership?.division.id ?? null,
  );

  const onLeaderboard =
    leaderboard.data != null &&
    leaderboard.data.some((e) => e.player_id === player.id);

  return (
    <section>
      <div style={{ marginBottom: 24 }}>
        <h2
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: 32,
            lineHeight: 1.1,
            color: "var(--ink)",
          }}
        >
          The Moment
        </h2>
        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            color: "var(--fg-muted)",
            fontStyle: "italic",
            marginTop: 4,
          }}
        >
          {new Date().toLocaleDateString("en-US", {
            month: "short",
            day: "numeric",
            year: "numeric",
          })}
        </p>
      </div>

      {leaderboard.loading ? (
        <div
          style={{
            padding: 20,
            textAlign: "center",
            color: "var(--fg-muted)",
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            fontStyle: "italic",
          }}
        >
          Loading…
        </div>
      ) : !activeMembership || !leaderboard.data || !onLeaderboard ? (
        <div
          style={{
            padding: 20,
            textAlign: "center",
            color: "var(--fg-muted)",
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            fontStyle: "italic",
            border: "1px dashed var(--border)",
            borderRadius: 6,
          }}
        >
          {!activeMembership
            ? "No active league memberships. Join a league to see your standings."
            : "You're not on the leaderboard yet. Standings appear after rounds complete."}
        </div>
      ) : (
        <article
          role="button"
          tabIndex={0}
          onClick={() => {
            setActiveTab("divisions");
            setDetailView({
              type: "division",
              id: activeMembership!.division.id,
            });
          }}
          onKeyDown={(e) => {
            if (
              e.currentTarget === e.target &&
              (e.key === "Enter" || e.key === " ")
            ) {
              e.preventDefault();
              setActiveTab("divisions");
              setDetailView({
                type: "division",
                id: activeMembership!.division.id,
              });
            }
          }}
          style={{
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: 16,
            padding: 16,
            cursor: "pointer",
          }}
          className="transition-shadow hover:shadow-[0_1px_4px_rgba(0,0,0,0.08)]"
        >
          {/* Post head */}
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Avatar name={player.name} />
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setDetailView({ type: "player", id: player.id });
              }}
              style={{
                all: "unset",
                cursor: "pointer",
                fontSize: 15,
                fontWeight: 700,
                color: "var(--fg)",
                lineHeight: 1.2,
              }}
              className="hover:underline"
            >
              {player.name}
            </button>
            <span
              style={{
                fontSize: 9,
                fontWeight: 700,
                letterSpacing: "0.1em",
                textTransform: "uppercase",
                color: "var(--ink)",
              }}
            >
              You
            </span>
            <span
              style={{
                marginLeft: "auto",
                fontSize: 13,
                color: "var(--fg-muted)",
                flexShrink: 0,
              }}
            >
              just now
            </span>
          </div>

          {/* Full-bleed leaderboard */}
          <LeaderboardTable
            entries={leaderboard.data}
            playerId={player.id}
            onRoundClick={(id) => {
              setActiveTab("rounds");
              setDetailView({ type: "round", id });
            }}
          />

          {/* Footer: league context + social actions */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
              marginTop: 12,
              paddingTop: 8,
              borderTop: "1px solid var(--border)",
            }}
          >
            {activeMembership ? (
              <div
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  gap: 5,
                  fontSize: 13,
                  fontFamily: "var(--font-serif)",
                }}
              >
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setActiveTab("leagues");
                    setDetailView({
                      type: "league",
                      id: activeMembership.league.id,
                    });
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    color: "var(--fg-muted)",
                    fontWeight: 600,
                  }}
                  className="hover:text-[var(--ink)] hover:underline"
                >
                  {activeMembership.league.name}
                </button>
                <span style={{ color: "var(--fg-subtle)" }}>·</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setActiveTab("divisions");
                    setDetailView({
                      type: "division",
                      id: activeMembership.division.id,
                    });
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    color: divisionColor(activeMembership.division.name),
                    fontWeight: 500,
                  }}
                  className="hover:underline"
                >
                  {activeMembership.division.name}
                </button>
              </div>
            ) : (
              <div />
            )}
            <div style={{ display: "flex", alignItems: "center", gap: 2 }}>
              {[IconComment, IconRepost, IconHeart, IconBookmark].map(
                (Icon, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={(e) => e.stopPropagation()}
                    className={clsx(
                      "rounded-full transition-colors",
                      "text-[var(--fg-muted)] hover:bg-[var(--accent-soft)] hover:text-[var(--ink)]",
                    )}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      padding: 8,
                      background: "none",
                      border: "none",
                      cursor: "pointer",
                    }}
                  >
                    <Icon />
                  </button>
                ),
              )}
            </div>
          </div>
        </article>
      )}
    </section>
  );
}
