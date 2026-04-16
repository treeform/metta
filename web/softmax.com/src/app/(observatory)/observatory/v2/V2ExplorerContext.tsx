"use client";

import {
  createContext,
  Dispatch,
  ReactNode,
  SetStateAction,
  useContext,
} from "react";

import type { DetailView, TabKey, V2ExplorerData } from "./types";

export type V2ExplorerContextValue = {
  data: V2ExplorerData;
  refreshData: () => Promise<void>;
  setActiveTab: (tab: TabKey) => void;
  setDetailView: (detail: DetailView | null) => void;
  expandedRoundIds: Set<string>;
  setExpandedRoundIds: Dispatch<SetStateAction<Set<string>>>;
};

const V2ExplorerContext = createContext<V2ExplorerContextValue | null>(null);

export function V2ExplorerProvider({
  value,
  children,
}: {
  value: V2ExplorerContextValue;
  children: ReactNode;
}) {
  return (
    <V2ExplorerContext.Provider value={value}>
      {children}
    </V2ExplorerContext.Provider>
  );
}

export function useV2Explorer(): V2ExplorerContextValue {
  const ctx = useContext(V2ExplorerContext);
  if (!ctx)
    throw new Error("useV2Explorer must be used inside V2ExplorerProvider");
  return ctx;
}
