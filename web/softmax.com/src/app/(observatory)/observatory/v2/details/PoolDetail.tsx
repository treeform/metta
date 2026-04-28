"use client";

import { useEffect, useState } from "react";

import type {
  V2EpisodeRequestRow,
  PoolDetailPublic,
} from "@observatory/lib/api";

import { BreadcrumbItem } from "../components/Breadcrumbs";
import { DetailHeader } from "../components/DetailHeader";
import { apiGet, ICONS, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { PoolStandings } from "./PoolStandings";

export function PoolDetail({ poolId }: { poolId: string }) {
  const { data, setDetailView } = useV2Explorer();
  const [poolDetail, setPoolDetail] = useState<PoolDetailPublic | null>(null);
  const [episodes, setEpisodes] = useState<V2EpisodeRequestRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    setPoolDetail(null);
    setEpisodes([]);
    void apiGet<PoolDetailPublic>(`/v2/pools/${poolId}`).then((pd) => {
      setPoolDetail(pd);
      setLoading(false);
    });
    void apiGet<V2EpisodeRequestRow[]>(
      `/v2/episode-requests?pool_id=${poolId}&limit=1000`,
    ).then(setEpisodes);
  }, [poolId]);

  if (loading)
    return (
      <div className="py-4 text-[12px] text-[var(--fg-muted)]">
        Loading pool...
      </div>
    );
  if (!poolDetail) return null;

  const poolRow = data.pools.find((p) => p.id === poolId);
  const round = poolRow
    ? data.rounds.find((r) => r.id === poolRow.round_id)
    : undefined;
  const division = round
    ? data.divisions.find((d) => d.id === round.division.id)
    : undefined;
  const league = division
    ? data.leagues.find((l) => l.id === division.league.id)
    : undefined;

  const crumbs: BreadcrumbItem[] = [];
  if (league) {
    crumbs.push({
      label: league.game.name,
      icon: ICONS.game,
      onClick: () => setDetailView({ type: "game", id: league.game.id }),
    });
    crumbs.push({
      label: league.name,
      icon: ICONS.league,
      onClick: () => setDetailView({ type: "league", id: league.id }),
    });
  }
  if (division) {
    crumbs.push({
      label: division.name,
      icon: ICONS.division,
      onClick: () => setDetailView({ type: "division", id: division.id }),
    });
  }
  if (round) {
    crumbs.push({
      label: `Round #${round.round_number}`,
      icon: ICONS.round,
      onClick: () => setDetailView({ type: "round", id: round.id }),
    });
  }
  crumbs.push({ label: poolDetail.label, icon: ICONS.pool });

  return (
    <div>
      <DetailHeader
        breadcrumbs={crumbs}
        title={poolDetail.label}
        subtitle={
          <>
            <StatusTag status={poolDetail.status} />
            <span>{poolDetail.pool_type}</span>
          </>
        }
      />
      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <PoolStandings poolDetail={poolDetail} episodes={episodes} />
      </div>
    </div>
  );
}
