"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo } from "react";

import {
  FOCUS_POLICY_QUERY_KEY,
  parseFocusedPolicyIds,
  withFocusedPolicyIds,
} from "./focusPolicyQuery";

const SESSION_KEY_PREFIX = "focus_policy:";

function readSessionFocusedIds(pathname: string): string[] {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY_PREFIX + pathname);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function writeSessionFocusedIds(pathname: string, ids: string[]) {
  try {
    if (ids.length > 0) {
      sessionStorage.setItem(
        SESSION_KEY_PREFIX + pathname,
        JSON.stringify(ids),
      );
    } else {
      sessionStorage.removeItem(SESSION_KEY_PREFIX + pathname);
    }
  } catch {
    // sessionStorage unavailable
  }
}

type UseFocusedPoliciesArgs = {
  initialFocusedPolicyIds?: string[];
  validPolicyIds: string[];
  orderedPolicyIds: string[];
};

type UseFocusedPoliciesResult = {
  focusedPolicyIds: string[];
  focusedPolicyIdSet: Set<string>;
  hasFocusedPolicies: boolean;
  setFocusedPolicyIds: (policyIds: string[]) => void;
  toggleFocusedPolicy: (policyId: string) => void;
};

export function useFocusedPolicies({
  initialFocusedPolicyIds = [],
  validPolicyIds,
  orderedPolicyIds,
}: UseFocusedPoliciesArgs): UseFocusedPoliciesResult {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const validPolicyIdSet = useMemo(
    () => new Set(validPolicyIds),
    [validPolicyIds],
  );

  const focusedPolicyIds = useMemo(() => {
    const raw = searchParams.get(FOCUS_POLICY_QUERY_KEY);
    // If the URL param exists (even empty), the user explicitly set focus state —
    // respect it without falling back to storage or defaults.
    if (raw !== null) {
      return parseFocusedPolicyIds(raw).filter((id) =>
        validPolicyIdSet.has(id),
      );
    }
    // No URL param (fresh navigation): fall back to sessionStorage, then server defaults
    const sessionIds = readSessionFocusedIds(pathname);
    const basePolicyIds =
      sessionIds.length > 0 ? sessionIds : initialFocusedPolicyIds;
    return basePolicyIds.filter((policyId) => validPolicyIdSet.has(policyId));
  }, [initialFocusedPolicyIds, pathname, searchParams, validPolicyIdSet]);

  // Persist to sessionStorage so selections survive tab switches
  useEffect(() => {
    writeSessionFocusedIds(pathname, focusedPolicyIds);
  }, [pathname, focusedPolicyIds]);

  const focusedPolicyIdSet = useMemo(
    () => new Set(focusedPolicyIds),
    [focusedPolicyIds],
  );
  const hasFocusedPolicies = focusedPolicyIds.length > 0;

  const setFocusedPolicyIds = useCallback(
    (policyIds: string[]) => {
      const nextPolicyIds = policyIds.filter((policyId) =>
        validPolicyIdSet.has(policyId),
      );
      const next = withFocusedPolicyIds(
        new URLSearchParams(searchParams.toString()),
        nextPolicyIds,
      );
      const query = next.toString();
      router.replace(query ? `${pathname}?${query}` : pathname, {
        scroll: false,
      });
    },
    [pathname, router, searchParams, validPolicyIdSet],
  );

  const toggleFocusedPolicy = useCallback(
    (policyId: string) => {
      if (!validPolicyIdSet.has(policyId)) {
        return;
      }
      const nextSet = new Set(focusedPolicyIds);
      if (nextSet.has(policyId)) {
        nextSet.delete(policyId);
      } else {
        nextSet.add(policyId);
      }

      const orderedFocusedPolicyIds = orderedPolicyIds.filter((id) =>
        nextSet.has(id),
      );
      setFocusedPolicyIds(orderedFocusedPolicyIds);
    },
    [focusedPolicyIds, orderedPolicyIds, setFocusedPolicyIds, validPolicyIdSet],
  );

  return {
    focusedPolicyIds,
    focusedPolicyIdSet,
    hasFocusedPolicies,
    setFocusedPolicyIds,
    toggleFocusedPolicy,
  };
}
