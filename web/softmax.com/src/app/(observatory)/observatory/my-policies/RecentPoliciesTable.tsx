"use client";

import Link from "next/link";
import {
  useContext,
  useDeferredValue,
  useEffect,
  useMemo,
  useState,
} from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { Input } from "@observatory/components/Input";
import { StyledLink } from "@observatory/components/StyledLink";
import { useClientMounted } from "@observatory/components/useClientMounted";
import type { PolicyRow, SeasonSummary } from "@observatory/lib/api";
import { myPoliciesRoute, policyRoute } from "@observatory/lib/routes";
import {
  formatDate,
  formatRelativeTime,
  parseDatetime,
} from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

import {
  loadLatestPoliciesPage,
  RECENT_POLICIES_PAGE_SIZE,
} from "./recentPolicies";

function buildPolicyDetailHref(
  policyName: string | null | undefined,
  params: { version?: number | null },
) {
  return policyName
    ? policyRoute({
        policyName,
        version: params.version,
      })
    : myPoliciesRoute();
}

function getLatestPolicyVersionInfo(policy: PolicyRow) {
  return policy.latest_version != null
    ? { name: policy.name, version: policy.latest_version }
    : null;
}

function matchesQuery(
  policy: PolicyRow,
  seasonsForVersion: string[],
  query: string,
): boolean {
  if (!query) {
    return true;
  }

  return [
    formatPolicyVersion(
      getLatestPolicyVersionInfo(policy),
      policy.latest_version_id ?? policy.id,
    ),
    policy.id,
    policy.latest_version_id,
    ...seasonsForVersion,
  ]
    .join("\n")
    .toLowerCase()
    .includes(query);
}

function formatStableTimestamp(value: string | null): string {
  const date = parseDatetime(value);
  if (!date) {
    return "—";
  }
  return date.toISOString().slice(0, 16).replace("T", " ");
}

function RelativeTimeCell({ value }: { value: string | null }) {
  const mounted = useClientMounted();
  const fallback = formatStableTimestamp(value);

  return (
    <td
      className="text-foreground-muted py-3 pr-4"
      title={mounted ? formatDate(value) : (value ?? undefined)}
    >
      {mounted ? formatRelativeTime(value) : fallback}
    </td>
  );
}

export function RecentPoliciesTable({
  initialPolicies,
  initialOffset,
  initialHasMoreRemote,
  memberships,
  seasons,
}: {
  initialPolicies: PolicyRow[];
  initialOffset: number;
  initialHasMoreRemote: boolean;
  memberships: Record<string, string[]>;
  seasons: SeasonSummary[];
}) {
  const { repo } = useContext(AppContext);
  const [loadedPolicies, setLoadedPolicies] = useState(initialPolicies);
  const [nextOffset, setNextOffset] = useState(initialOffset);
  const [hasMoreRemote, setHasMoreRemote] = useState(initialHasMoreRemote);
  const [visibleCount, setVisibleCount] = useState(RECENT_POLICIES_PAGE_SIZE);
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query.trim().toLowerCase());
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState<string | null>(null);
  const seasonDisplayNameByName = useMemo(
    () => new Map(seasons.map((season) => [season.name, season.display_name])),
    [seasons],
  );

  useEffect(() => {
    setVisibleCount(RECENT_POLICIES_PAGE_SIZE);
  }, [deferredQuery]);

  const filteredPolicies = useMemo(
    () =>
      loadedPolicies.filter((policy) =>
        matchesQuery(
          policy,
          (memberships[policy.latest_version_id ?? ""] ?? []).map(
            (seasonName) =>
              seasonDisplayNameByName.get(seasonName) ?? seasonName,
          ),
          deferredQuery,
        ),
      ),
    [deferredQuery, loadedPolicies, memberships, seasonDisplayNameByName],
  );
  const visiblePolicies = filteredPolicies.slice(0, visibleCount);
  const hasMoreLoadedMatches = visibleCount < filteredPolicies.length;
  const canShowMore = hasMoreLoadedMatches || hasMoreRemote;

  async function handleShowMore() {
    if (hasMoreLoadedMatches) {
      setVisibleCount((current) => current + RECENT_POLICIES_PAGE_SIZE);
      return;
    }

    if (!hasMoreRemote || isLoadingMore) {
      return;
    }

    setIsLoadingMore(true);
    setLoadMoreError(null);
    try {
      const response = await loadLatestPoliciesPage(repo, {
        offset: nextOffset,
      });
      setLoadedPolicies((current) => [...current, ...response.entries]);
      setNextOffset(response.nextOffset);
      setHasMoreRemote(response.hasMoreRemote);
      setVisibleCount((current) => current + RECENT_POLICIES_PAGE_SIZE);
    } catch (error) {
      setLoadMoreError(
        error instanceof Error
          ? error.message
          : "Failed to load more policies.",
      );
    } finally {
      setIsLoadingMore(false);
    }
  }

  function handleShowLess() {
    setVisibleCount(RECENT_POLICIES_PAGE_SIZE);
  }

  return (
    <div className="space-y-4">
      <div className="w-full md:max-w-sm">
        <Input
          value={query}
          onChange={setQuery}
          placeholder="Filter by policy, version ID, or season..."
          size="md"
        />
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-border border-b text-left">
              <th className="text-foreground-muted px-0 py-2 font-medium">
                Policy
              </th>
              <th className="text-foreground-muted px-0 py-2 font-medium">
                Updated
              </th>
              <th className="text-foreground-muted px-0 py-2 font-medium">
                Seasons
              </th>
            </tr>
          </thead>
          <tbody>
            {visiblePolicies.map((policy) => {
              const latestVersionId = policy.latest_version_id;
              const seasonsForVersion = (
                memberships[latestVersionId ?? ""] ?? []
              )
                .map(
                  (seasonName) =>
                    seasonDisplayNameByName.get(seasonName) ?? seasonName,
                )
                .sort((left, right) => left.localeCompare(right));
              return (
                <tr
                  key={policy.id}
                  className="border-border border-b last:border-b-0"
                >
                  <td className="py-3 pr-4">
                    <StyledLink
                      href={buildPolicyDetailHref(policy.name, {
                        version: policy.latest_version,
                      })}
                      className="font-medium"
                    >
                      {formatPolicyVersion(
                        getLatestPolicyVersionInfo(policy),
                        latestVersionId ?? policy.id,
                      )}
                    </StyledLink>
                  </td>
                  <RelativeTimeCell
                    value={
                      policy.latest_version_created_at ?? policy.created_at
                    }
                  />
                  <td className="py-3">
                    {seasonsForVersion.length === 0 ? (
                      <span className="text-foreground-muted">
                        Not submitted
                      </span>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        {seasonsForVersion.map((seasonName) => (
                          <Link
                            key={`${policy.id}-${seasonName}`}
                            href={buildPolicyDetailHref(policy.name, {
                              version: policy.latest_version,
                            })}
                            className="bg-surface-alt text-foreground-muted hover:text-foreground rounded-full px-2.5 py-1 text-xs no-underline"
                          >
                            {seasonName}
                          </Link>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {loadMoreError && (
        <div className="text-sm text-red-600 dark:text-red-400">
          {loadMoreError}
        </div>
      )}

      <div className="flex items-center gap-3">
        <div className="text-foreground-muted text-sm">
          Showing {visiblePolicies.length} of {filteredPolicies.length}
        </div>
        {canShowMore && (
          <Button
            onClick={() => {
              void handleShowMore();
            }}
            theme="tertiary"
            size="sm"
            disabled={isLoadingMore}
          >
            {isLoadingMore ? "Loading..." : "Show more"}
          </Button>
        )}
        {visibleCount > RECENT_POLICIES_PAGE_SIZE && (
          <Button onClick={handleShowLess} theme="tertiary" size="sm">
            Show less
          </Button>
        )}
        {deferredQuery && hasMoreRemote && (
          <div className="text-foreground-muted text-sm">
            Search is local to loaded policies. Load more to search older
            uploads.
          </div>
        )}
      </div>
    </div>
  );
}
