"use client";

import { useCallback, useEffect, useState } from "react";

import type { DetailView, TabKey } from "./types";

const DETAIL_TYPES = new Set<DetailView["type"]>([
  "league",
  "division",
  "round",
  "pool",
  "episode-request",
  "coworld",
  "player",
]);

function parseHashValue(hashValue: string): {
  tab: TabKey;
  detail: DetailView | null;
  gameOfWeek: boolean;
} {
  const hash = hashValue.replace(/^#/, "");
  const params = new URLSearchParams(hash);
  const tab = (params.get("tab") ?? "you") as TabKey;
  const detailStr = params.get("detail");
  let detail: DetailView | null = null;
  if (detailStr) {
    const [type, id] = detailStr.split(":");
    if (id && DETAIL_TYPES.has(type as DetailView["type"])) {
      detail = { type: type as DetailView["type"], id };
    }
  }
  return { tab, detail, gameOfWeek: params.get("game_of_week") === "1" };
}

function readHashState() {
  if (typeof window === "undefined") {
    return { tab: "you" as TabKey, detail: null, gameOfWeek: false };
  }
  return parseHashValue(window.location.hash);
}

export function useV2ExplorerHashState() {
  const [activeTab, setActiveTab] = useState<TabKey>(() => readHashState().tab);
  const [detailView, setDetailView] = useState<DetailView | null>(
    () => readHashState().detail,
  );
  const [gameOfWeekRequested, setGameOfWeekRequested] = useState(
    () => readHashState().gameOfWeek,
  );

  const parseHash = useCallback(
    (): {
      tab: TabKey;
      detail: DetailView | null;
      gameOfWeek: boolean;
    } => readHashState(),
    [],
  );

  const syncHash = useCallback(
    (tab: TabKey, detail: DetailView | null, gameOfWeek: boolean) => {
      const parts = [`tab=${tab}`];
      if (detail) parts.push(`detail=${detail.type}:${detail.id}`);
      if (gameOfWeek) parts.push("game_of_week=1");
      const newHash = parts.join("&");
      if (window.location.hash !== `#${newHash}`) {
        window.location.hash = newHash;
      }
    },
    [],
  );

  useEffect(() => {
    const { tab, detail, gameOfWeek } = parseHash();
    setActiveTab(tab);
    setDetailView(detail);
    setGameOfWeekRequested(gameOfWeek);
  }, [parseHash]);

  useEffect(() => {
    syncHash(activeTab, detailView, gameOfWeekRequested);
  }, [activeTab, detailView, gameOfWeekRequested, syncHash]);

  useEffect(() => {
    function onHashChange() {
      const { tab, detail, gameOfWeek } = parseHash();
      setActiveTab(tab);
      setDetailView(detail);
      setGameOfWeekRequested(gameOfWeek);
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [parseHash]);

  return {
    activeTab,
    setActiveTab,
    detailView,
    setDetailView,
    gameOfWeekRequested,
    setGameOfWeekRequested,
  };
}
