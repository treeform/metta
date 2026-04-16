"use client";

import { Dispatch, SetStateAction, useState } from "react";

export function useExpandableRows<T = string>(): {
  expandedIds: Set<T>;
  setExpandedIds: Dispatch<SetStateAction<Set<T>>>;
  reset: () => void;
} {
  const [expandedIds, setExpandedIds] = useState<Set<T>>(new Set());
  return {
    expandedIds,
    setExpandedIds,
    reset: () => setExpandedIds(new Set()),
  };
}
