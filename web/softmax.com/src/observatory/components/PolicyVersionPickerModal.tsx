"use client";

import clsx from "clsx";
import { FC, use, useEffect, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import type { PolicyVersionRow } from "@observatory/lib/api";
import { getDisplayMessage } from "@observatory/lib/error-classification";

import { Button } from "./Button";
import { Spinner } from "./Spinner";

const SEARCH_LIMIT = 20;
const SEARCH_DEBOUNCE_MS = 200;
const POLICY_SEARCH_VERSION_RE = /^(.*?)(?::v|:)(\d+)$/i;

function formatPolicyVersionLabel(
  policyVersion: Pick<PolicyVersionRow, "name" | "version">,
): string {
  return `${policyVersion.name}:v${policyVersion.version}`;
}

function formatPolicyVersionBadge(version: number): string {
  return `v${version}`;
}

type PlayerPolicyScope = {
  playerId: string;
  includeUnbound?: boolean;
};

export const PolicyVersionPickerModal: FC<{
  instanceId: string;
  value: PolicyVersionRow | null;
  onChange: (value: PolicyVersionRow | null) => void;
  placeholder?: string;
  mineOnly?: boolean;
  playerScope?: PlayerPolicyScope;
  allowInternalCrossUserSearch?: boolean;
}> = ({
  instanceId,
  value,
  onChange,
  placeholder = "Search policies...",
  mineOnly = true,
  playerScope,
  allowInternalCrossUserSearch = false,
}) => {
  const { repo, isSoftmaxTeamMember } = use(AppContext);
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PolicyVersionRow[]>([]);
  const [includeOtherUserPolicies, setIncludeOtherUserPolicies] =
    useState(false);
  const [expandedPolicyId, setExpandedPolicyId] = useState<string | null>(null);
  const [versionsByPolicyId, setVersionsByPolicyId] = useState<
    Record<string, PolicyVersionRow[]>
  >({});
  const [versionsLoadingPolicyId, setVersionsLoadingPolicyId] = useState<
    string | null
  >(null);
  const [versionErrorsByPolicyId, setVersionErrorsByPolicyId] = useState<
    Record<string, string>
  >({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const trimmedQuery = query.trim();
  const showingLatestPerPolicy = !POLICY_SEARCH_VERSION_RE.test(trimmedQuery);
  const searchAcrossUsers =
    allowInternalCrossUserSearch &&
    isSoftmaxTeamMember &&
    includeOtherUserPolicies;
  const scopedMineOnly = mineOnly && !searchAcrossUsers;
  const scopedPlayerId =
    scopedMineOnly && playerScope ? playerScope.playerId : undefined;
  const includeUnboundPlayer =
    scopedMineOnly && playerScope
      ? (playerScope.includeUnbound ?? false)
      : false;

  const close = () => {
    setIsOpen(false);
    setQuery("");
    setError(null);
    setExpandedPolicyId(null);
  };

  const toggleVersions = (policyId: string) => {
    if (expandedPolicyId === policyId) {
      setExpandedPolicyId(null);
      return;
    }

    setExpandedPolicyId(policyId);
    if (versionsByPolicyId[policyId] || versionsLoadingPolicyId === policyId) {
      return;
    }

    setVersionsLoadingPolicyId(policyId);
    setVersionErrorsByPolicyId((current) => {
      if (!(policyId in current)) return current;
      const next = { ...current };
      delete next[policyId];
      return next;
    });

    repo
      .getVersionsForPolicy(policyId, {
        limit: 50,
        ...(scopedMineOnly ? { mine: true } : {}),
        ...(scopedPlayerId ? { player_id: scopedPlayerId } : {}),
        ...(includeUnboundPlayer ? { include_unbound_player: true } : {}),
      })
      .then((response) => {
        setVersionsByPolicyId((current) => ({
          ...current,
          [policyId]: response.entries,
        }));
      })
      .catch((err: unknown) => {
        setVersionErrorsByPolicyId((current) => ({
          ...current,
          [policyId]:
            err instanceof Error
              ? getDisplayMessage(err)
              : "Failed to load versions",
        }));
      })
      .finally(() => {
        setVersionsLoadingPolicyId((current) =>
          current === policyId ? null : current,
        );
      });
  };

  useEffect(() => {
    if (!isOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    setExpandedPolicyId(null);

    let ignore = false;
    setLoading(true);
    setError(null);

    const timeoutId = setTimeout(() => {
      repo
        .searchPolicyVersions({
          q: query,
          limit: SEARCH_LIMIT,
          latest_per_policy: showingLatestPerPolicy,
          ...(scopedMineOnly ? { mine: true } : {}),
          ...(scopedPlayerId ? { player_id: scopedPlayerId } : {}),
          ...(includeUnboundPlayer ? { include_unbound_player: true } : {}),
        })
        .then((response) => {
          if (ignore) return;
          setResults(response.entries);
        })
        .catch((err: unknown) => {
          if (ignore) return;
          setError(
            err instanceof Error
              ? getDisplayMessage(err)
              : "Failed to load policies",
          );
        })
        .finally(() => {
          if (ignore) return;
          setLoading(false);
        });
    }, SEARCH_DEBOUNCE_MS);

    return () => {
      ignore = true;
      clearTimeout(timeoutId);
    };
  }, [
    includeUnboundPlayer,
    isOpen,
    query,
    repo,
    scopedMineOnly,
    scopedPlayerId,
    showingLatestPerPolicy,
  ]);

  useEffect(() => {
    setResults([]);
    setExpandedPolicyId(null);
    setVersionsByPolicyId({});
    setVersionErrorsByPolicyId({});
  }, [includeUnboundPlayer, scopedMineOnly, scopedPlayerId]);

  return (
    <>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          className={clsx(
            "border-border-strong bg-surface text-foreground flex min-h-8 w-full appearance-none items-center justify-between rounded-lg border px-3 py-2 text-left text-sm shadow-none",
            "focus:border-accent focus:ring-accent-soft focus:ring-2 focus:outline-none",
          )}
        >
          <span className={clsx("truncate", !value && "text-foreground-muted")}>
            {value ? formatPolicyVersionLabel(value) : placeholder}
          </span>
          <span className="text-foreground-muted ml-3 text-xs">
            {value ? "Change" : "Browse"}
          </span>
        </button>
        {value && (
          <Button onClick={() => onChange(null)} theme="tertiary" size="sm">
            Clear
          </Button>
        )}
      </div>

      {isOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              close();
            }
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={`${instanceId}-title`}
            className="bg-surface border-border-strong flex h-[38rem] max-h-[calc(100vh-2rem)] w-[42rem] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-xl border shadow-[0_28px_90px_rgba(0,0,0,0.45)]"
          >
            <div className="border-border flex items-start justify-between gap-4 border-b px-5 py-4">
              <div>
                <div className="text-foreground-muted text-[11px] font-semibold tracking-[0.14em] uppercase">
                  Policy Search
                </div>
                <h2
                  id={`${instanceId}-title`}
                  className="mt-1 text-lg font-semibold"
                >
                  Select Policy Version
                </h2>
                <p className="text-foreground-muted mt-1 text-sm">
                  Search by policy name, or use <code>policy:v12</code> to jump
                  to an exact version.
                </p>
              </div>
              <Button onClick={close} theme="tertiary" size="sm">
                Close
              </Button>
            </div>

            <div className="border-border bg-surface-alt/35 border-b px-5 py-4">
              <input
                autoFocus
                type="text"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={placeholder}
                className={clsx(
                  "border-border-strong bg-surface text-foreground box-border w-full rounded-lg border px-3 py-2.5 text-sm",
                  "focus:border-accent focus:ring-accent-soft focus:ring-2 focus:outline-none",
                )}
              />
              <div className="text-foreground-muted mt-3 flex flex-wrap items-center gap-2 text-[11px]">
                <span className="font-semibold tracking-[0.12em] uppercase">
                  Try
                </span>
                <code className="bg-surface rounded-full px-2 py-1 font-mono">
                  policy-name
                </code>
                <code className="bg-surface rounded-full px-2 py-1 font-mono">
                  policy-name:v12
                </code>
              </div>
              {allowInternalCrossUserSearch && isSoftmaxTeamMember ? (
                <label className="border-border bg-surface mt-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-[12px]">
                  <input
                    type="checkbox"
                    checked={includeOtherUserPolicies}
                    onChange={(event) => {
                      setIncludeOtherUserPolicies(event.target.checked);
                      setError(null);
                      setExpandedPolicyId(null);
                    }}
                    className="h-3.5 w-3.5 accent-[var(--accent-strong)]"
                  />
                  <span className="text-foreground-muted">
                    <span className="text-foreground mr-2 font-semibold">
                      Internal only
                    </span>
                    Search policies uploaded by other users
                  </span>
                </label>
              ) : null}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-3 py-3">
              {loading ? (
                <div className="text-foreground-muted flex items-center gap-2 rounded-lg px-3 py-6 text-sm">
                  <Spinner size="sm" />
                  Loading policy versions...
                </div>
              ) : error ? (
                <div className="rounded-lg px-3 py-6 text-sm text-red-600">
                  {error}
                </div>
              ) : results.length === 0 ? (
                <div className="text-foreground-muted rounded-lg px-3 py-6 text-sm">
                  No policy versions found.
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="text-foreground-muted px-1 text-[11px] font-semibold tracking-[0.12em] uppercase">
                    {results.length} result{results.length === 1 ? "" : "s"}
                  </div>
                  {results.map((result) => {
                    const isSelected = result.id === value?.id;
                    const isExpanded = expandedPolicyId === result.policy_id;
                    const expandedVersions =
                      versionsByPolicyId[result.policy_id];
                    const versionError =
                      versionErrorsByPolicyId[result.policy_id];
                    return (
                      <div
                        key={result.id}
                        className={clsx(
                          "border-border bg-surface-alt/15 hover:border-border-strong hover:bg-surface-alt/35 rounded-xl border px-4 py-3 shadow-none transition-colors",
                          isSelected && "border-accent bg-accent-soft/70",
                        )}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <button
                            type="button"
                            className={clsx(
                              "min-w-0 flex-1 appearance-none border-0 bg-transparent p-0 text-left shadow-none outline-none",
                              "focus-visible:ring-accent-soft focus-visible:ring-2",
                            )}
                            onClick={() => {
                              onChange(result);
                              close();
                            }}
                          >
                            <div className="truncate text-sm leading-5 font-semibold">
                              {result.name}
                            </div>
                            <div className="text-foreground-muted mt-1 text-xs leading-4">
                              {isSelected
                                ? "Currently selected"
                                : "Latest available version"}
                            </div>
                            <div className="text-foreground-muted mt-2 font-mono text-[11px] leading-4">
                              {formatPolicyVersionLabel(result)}
                            </div>
                          </button>
                          <div className="flex shrink-0 items-center gap-2 pt-0.5">
                            {showingLatestPerPolicy && (
                              <button
                                type="button"
                                className={clsx(
                                  "border-border text-foreground-muted hover:border-border-strong hover:text-foreground appearance-none rounded-full border bg-transparent px-2.5 py-1 text-[11px] font-medium shadow-none transition-colors",
                                  isExpanded &&
                                    "border-accent bg-accent-soft text-accent-strong",
                                )}
                                onClick={() => toggleVersions(result.policy_id)}
                              >
                                {isExpanded ? "Hide versions" : "See versions"}
                              </button>
                            )}
                            <span
                              className={clsx(
                                "bg-surface text-foreground-muted shrink-0 rounded-full px-2 py-1 text-[10px] font-semibold uppercase",
                                isSelected &&
                                  "bg-accent text-white dark:text-white",
                              )}
                            >
                              {formatPolicyVersionBadge(result.version)}
                            </span>
                          </div>
                        </div>

                        {showingLatestPerPolicy && isExpanded && (
                          <div className="border-border-subtle mt-3 border-t pt-3">
                            {versionsLoadingPolicyId === result.policy_id ? (
                              <div className="text-foreground-muted flex items-center gap-2 px-1 py-2 text-sm">
                                <Spinner size="sm" />
                                Loading versions...
                              </div>
                            ) : versionError ? (
                              <div className="px-1 py-2 text-sm text-red-600">
                                {versionError}
                              </div>
                            ) : (
                              <div className="space-y-2">
                                {expandedVersions?.map((versionRow) => {
                                  const isExpandedSelected =
                                    versionRow.id === value?.id;
                                  return (
                                    <button
                                      key={versionRow.id}
                                      type="button"
                                      className={clsx(
                                        "border-border text-foreground hover:border-border-strong hover:bg-surface-alt/60 w-full appearance-none rounded-lg border bg-transparent px-3 py-2 text-left shadow-none transition-colors outline-none",
                                        "focus-visible:border-accent focus-visible:ring-accent-soft focus-visible:ring-2",
                                        isExpandedSelected &&
                                          "border-accent bg-accent-soft/70",
                                      )}
                                      onClick={() => {
                                        onChange(versionRow);
                                        close();
                                      }}
                                    >
                                      <div className="flex items-center justify-between gap-3">
                                        <div className="min-w-0">
                                          <div className="truncate text-sm font-medium">
                                            {formatPolicyVersionLabel(
                                              versionRow,
                                            )}
                                          </div>
                                          <div className="text-foreground-muted mt-1 text-xs">
                                            {isExpandedSelected
                                              ? "Currently selected"
                                              : "Select this version"}
                                          </div>
                                        </div>
                                        <span className="text-foreground-muted font-mono text-[11px]">
                                          {versionRow.created_at
                                            .slice(0, 10)
                                            .replaceAll("-", "/")}
                                        </span>
                                      </div>
                                    </button>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
};
