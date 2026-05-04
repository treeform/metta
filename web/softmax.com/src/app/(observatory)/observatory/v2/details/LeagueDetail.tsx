"use client";

import { useMemo, useState } from "react";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionTabs } from "../components/DivisionTabs";
import { UnifiedLeaderboard } from "../components/UnifiedLeaderboard";
import { SubmitPolicyForm } from "../components/SubmitPolicyForm";
import { formatDate, useGameColorMap } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function LeagueDetail({ leagueId }: { leagueId: string }) {
  const { data, refreshData, setDetailView, setActiveTab } = useV2Explorer();
  const gameColorMap = useGameColorMap(data.games);
  const [scrollToDivisionId, setScrollToDivisionId] = useState<string | null>(
    null,
  );

  const league = data.leagues.find((l) => l.id === leagueId);

  const leagueDivisions = useMemo(
    () =>
      league
        ? data.divisions
            .filter((d) => d.league.id === league.id)
            .sort((a, b) => a.level - b.level)
        : [],
    [data.divisions, league],
  );

  const allLeagueMemberships = useMemo(
    () =>
      league
        ? data.leaguePolicyMemberships.filter((p) => p.league.id === league.id)
        : [],
    [data.leaguePolicyMemberships, league],
  );

  const activeMemberships = useMemo(
    () => allLeagueMemberships.filter((p) => p.is_active),
    [allLeagueMemberships],
  );

  if (!league) {
    return (
      <div className="py-16 text-center">
        <div className="text-[15px] text-[var(--fg-muted)]">
          League not found
        </div>
        <button
          type="button"
          onClick={() => setActiveTab("leagues")}
          className="mt-3 text-[13px] font-semibold text-[var(--accent-strong)] hover:underline"
        >
          Back to Leagues
        </button>
      </div>
    );
  }

  const subtitle =
    league.description ||
    `${leagueDivisions.length} division${leagueDivisions.length !== 1 ? "s" : ""} · ${activeMemberships.length} active player${activeMemberships.length !== 1 ? "s" : ""} · ${league.mod.name}`;

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "Leagues",
            onClick: () => {
              setDetailView(null);
              setActiveTab("leagues");
            },
          },
          {
            label: league.game.name,
            onClick: () => setDetailView({ type: "game", id: league.game.id }),
          },
          { label: league.name },
        ]}
        title={league.name}
        subtitle={subtitle}
      />

      {/* League info (left) + Submit CTA (right) */}
      <section className="grid grid-cols-1 gap-5 pb-5 xl:grid-cols-[1fr_300px]">
        <div className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-[13px]">
          <span className="text-[var(--fg-muted)]">Game</span>
          <button
            type="button"
            onClick={() => setDetailView({ type: "game", id: league.game.id })}
            className="text-left font-semibold text-[var(--accent-strong)] hover:underline"
          >
            {league.game.name}
          </button>

          <span className="text-[var(--fg-muted)]">Mod</span>
          <button
            type="button"
            onClick={() => setDetailView({ type: "mod", id: league.mod.id })}
            className="text-left font-semibold text-[var(--accent-strong)] hover:underline"
          >
            {league.mod.name}
          </button>

          <span className="text-[var(--fg-muted)]">Created</span>
          <span>{formatDate(league.created_at)}</span>

          <span className="text-[var(--fg-muted)]">Active policies</span>
          <span>{activeMemberships.length}</span>
        </div>

        <div className="xl:pl-5">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={() => void refreshData()}
            title="Submit to League"
            variant="inline"
            instanceId={`league-detail-submit-${league.id}`}
          />
        </div>
      </section>

      {/* Divisions */}
      {leagueDivisions.length > 0 && (
        <section
          className="border-l-2 pl-5"
          style={{
            borderColor:
              gameColorMap.get(league.game.id) ?? "var(--accent-strong)",
          }}
        >
          <h2 className="mb-4 text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
            Divisions
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {leagueDivisions.map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => setDetailView({ type: "division", id: d.id })}
                className="group flex items-center justify-between gap-3 border-b-2 border-[var(--border)] px-1 py-3 text-left transition-colors hover:border-[var(--accent-strong)]"
              >
                <div className="min-w-0">
                  <span className="block text-[16px] font-[var(--font-serif)] font-semibold text-[var(--ink)] group-hover:text-[var(--accent-strong)]">
                    {d.name}
                  </span>
                  <span className="mt-0.5 block text-[12px] text-[var(--fg-muted)]">
                    Level {d.level}
                    {d.description ? ` · ${d.description}` : ""}
                  </span>
                </div>
                <span className="shrink-0 text-[14px] text-[var(--fg-muted)] transition-colors group-hover:text-[var(--accent-strong)]">
                  &rarr;
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Two-column: Standings + Active Policies */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        {/* Standings */}
        <section>
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Standings
            </h2>
            {activeMemberships.length > 0 && (
              <span className="text-[11.5px] text-[var(--fg-muted)]">
                {activeMemberships.length} player
                {activeMemberships.length !== 1 ? "s" : ""} enrolled
              </span>
            )}
          </div>
          {leagueDivisions.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
              No divisions configured.
            </div>
          ) : (
            <div className="ink-scroll-y max-h-[calc(100dvh-20rem)] overflow-x-hidden">
              {leagueDivisions.length > 1 && (
                <DivisionTabs
                  divisions={leagueDivisions}
                  selectedId={scrollToDivisionId}
                  onSelect={setScrollToDivisionId}
                />
              )}
              <UnifiedLeaderboard
                divisions={leagueDivisions}
                scrollToDivisionId={scrollToDivisionId}
              />
            </div>
          )}
        </section>

        {/* Active Policies */}
        <section className="border-l border-[var(--border)]">
          <div className="mb-3 flex items-center gap-3 pl-5">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Active Policies
            </h2>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {activeMemberships.length} total
            </span>
          </div>
          {activeMemberships.length === 0 ? (
            <p className="pl-5 text-[13px] text-[var(--fg-muted)] italic">
              No policies submitted yet.
            </p>
          ) : (
            <div className="ink-scroll-y max-h-[600px] overflow-x-hidden">
              {activeMemberships.map((m) => (
                <a
                  key={m.id}
                  href={`/observatory/policies/versions/${m.policy_version.id}`}
                  className="group flex w-full items-center justify-between gap-3 border-b border-[rgba(0,0,0,0.06)] py-2 pl-5 text-left text-[13px] no-underline transition-colors hover:bg-[var(--surface-alt)]"
                >
                  <div className="min-w-0">
                    <span className="block truncate text-[15px] font-[var(--font-serif)] text-[var(--ink)]">
                      {m.policy_version.label}
                    </span>
                    <span className="mt-0.5 block text-[11px] text-[var(--fg-muted)]">
                      {m.division.name}
                      {m.player && (
                        <>
                          {" · "}
                          <button
                            type="button"
                            onClick={(e) => {
                              e.preventDefault();
                              setDetailView({
                                type: "player",
                                id: m.player!.id,
                              });
                            }}
                            className="text-[var(--accent-strong)] no-underline hover:underline"
                          >
                            {m.player.name}
                          </button>
                        </>
                      )}
                    </span>
                  </div>
                  {m.is_champion && (
                    <span className="shrink-0 pr-3 text-[10px] font-bold tracking-[0.08em] text-[var(--ink-gold)] uppercase">
                      Champion
                    </span>
                  )}
                </a>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
