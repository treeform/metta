"use client";

import {
  createContext,
  Dispatch,
  ReactNode,
  SetStateAction,
  useContext,
} from "react";

import type { PlayerResponse } from "@observatory/lib/api";

import type { MyOverview } from "./hooks/useMyOverview";
import type { DetailView, TabKey, V2ExplorerData } from "./types";

export type MyOverviewState = {
  data: MyOverview | null;
  loading: boolean;
  error: Error | null;
  refresh: () => void;
};

export type V2ExplorerContextValue = {
  data: V2ExplorerData;
  deferredLoading: boolean;
  myOverview: MyOverviewState;
  selectedPlayer: PlayerResponse | null;
  selectedPlayerId: string | null;
  setSelectedPlayerId: Dispatch<SetStateAction<string | null>>;
  refreshData: () => Promise<void>;
  roundsHasMore: boolean;
  loadingMoreRounds: boolean;
  loadMoreRounds: () => Promise<V2ExplorerData["rounds"]>;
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
