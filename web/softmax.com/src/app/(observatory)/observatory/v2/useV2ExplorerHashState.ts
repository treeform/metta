"use client";

import { useCallback, useEffect, useState } from "react";

import type { DetailView, TabKey } from "./types";

function parseHashValue(hashValue: string): {
  tab: TabKey;
  detail: DetailView | null;
} {
  const hash = hashValue.replace(/^#/, "");
  const params = new URLSearchParams(hash);
  const tab = (params.get("tab") ?? "you") as TabKey;
  const detailStr = params.get("detail");
  let detail: DetailView | null = null;
  if (detailStr) {
    const [type, id] = detailStr.split(":");
    if (type && id) detail = { type: type as DetailView["type"], id };
  }
  return { tab, detail };
}

function readHashState() {
  if (typeof window === "undefined") {
    return { tab: "you" as TabKey, detail: null };
  }
  return parseHashValue(window.location.hash);
}

export function useV2ExplorerHashState() {
  const [activeTab, setActiveTab] = useState<TabKey>(() => readHashState().tab);
  const [detailView, setDetailView] = useState<DetailView | null>(
    () => readHashState().detail,
  );

  const parseHash = useCallback(
    (): {
      tab: TabKey;
      detail: DetailView | null;
    } => readHashState(),
    [],
  );

  const syncHash = useCallback((tab: TabKey, detail: DetailView | null) => {
    const parts = [`tab=${tab}`];
    if (detail) parts.push(`detail=${detail.type}:${detail.id}`);
    const newHash = parts.join("&");
    if (window.location.hash !== `#${newHash}`) {
      window.location.hash = newHash;
    }
  }, []);

  useEffect(() => {
    const { tab, detail } = parseHash();
    setActiveTab(tab);
    setDetailView(detail);
  }, [parseHash]);

  useEffect(() => {
    syncHash(activeTab, detailView);
  }, [activeTab, detailView, syncHash]);

  useEffect(() => {
    function onHashChange() {
      const { tab, detail } = parseHash();
      setActiveTab(tab);
      setDetailView(detail);
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [parseHash]);

  return {
    activeTab,
    setActiveTab,
    detailView,
    setDetailView,
  };
}
