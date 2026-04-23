"use client";

import { useCallback, useEffect, useState } from "react";

import type { DetailView, TabKey } from "./types";

export function useV2ExplorerHashState() {
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [detailView, setDetailView] = useState<DetailView | null>(null);

  const parseHash = useCallback((): {
    tab: TabKey;
    detail: DetailView | null;
  } => {
    const hash = window.location.hash.replace(/^#/, "");
    const params = new URLSearchParams(hash);
    const rawTab = params.get("tab") ?? "overview";
    const tab = (
      rawTab === "games" || rawTab === "mods" || rawTab === "divisions"
        ? "leagues"
        : rawTab
    ) as TabKey;
    const detailStr = params.get("detail");
    let detail: DetailView | null = null;
    if (detailStr) {
      const [type, id] = detailStr.split(":");
      if (type && id) detail = { type: type as DetailView["type"], id };
    }
    return { tab, detail };
  }, []);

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
