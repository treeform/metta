"use client";

import { useMemo } from "react";

import { useV2Explorer } from "../V2ExplorerContext";

export function useMineIds(): Set<string> {
  const { myOverview } = useV2Explorer();
  return useMemo(() => {
    const s = new Set<string>();
    for (const p of myOverview.data?.players ?? []) s.add(p.id);
    return s;
  }, [myOverview.data?.players]);
}
