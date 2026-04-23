"use client";

import clsx from "clsx";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FC, Fragment, useCallback, useMemo, useTransition } from "react";

import { policyVersionRoute } from "@observatory/lib/routes";

import type { ProgressResponse, StageStats } from "@observatory/lib/api";
import {
  buildStageProgressItems,
  type StageProgressItem,
} from "@observatory/lib/tournament/viewModels";

import {
  FOCUS_POLICY_QUERY_KEY,
  withFocusedPolicyIds,
} from "./players/focusPolicyQuery";
import { resolveSelectedStage } from "./stageSelection";

type ProgressStage = ProgressResponse["stage_flow"][number];

type StageGroup = {
  label: string | null;
  items: (StageProgressItem & { status: string })[];
};

function groupStages(
  items: (StageProgressItem & { status: string })[],
): StageGroup[] {
  const groups: StageGroup[] = [];
  for (const item of items) {
    const colonIdx = item.title.indexOf(":");
    const label = colonIdx > 0 ? item.title.slice(0, colonIdx).trim() : null;
    const last = groups[groups.length - 1];
    if (label && last && last.label === label) {
      last.items.push(item);
    } else {
      groups.push({ label, items: [item] });
    }
  }
  return groups;
}

function formatCount(count: number | null, label: string): string {
  if (count === null) return "";
  return `${count.toLocaleString()} ${label}`;
}

type PodiumEntry = {
  rank: number;
  name: string | null;
  version: number | null;
  policyId?: string;
};

function formatEntryLabel(entry: PodiumEntry): string {
  const name = entry.name ?? "?";
  return entry.version != null ? `${name}:v${entry.version}` : name;
}

type UserStandingEntry = {
  policyId: string;
  name: string | null;
  version: number | null;
  rank: number;
  totalRanked: number;
  stageLabel: string;
  stagePool?: string;
  stageIndex?: number;
  score: number | null;
};

export const StageProgress: FC<{
  stageFlow: ProgressStage[];
  stages: StageStats[];
  defaultStage: string;
  started: boolean;
  stagePodiums?: Record<string, PodiumEntry[]>;
  scorePoliciesPool?: string;
  userStandings?: UserStandingEntry[];
}> = ({
  stageFlow,
  stages,
  defaultStage,
  started,
  stagePodiums,
  scorePoliciesPool,
  userStandings,
}) => {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [, startTransition] = useTransition();
  const progressItems = buildStageProgressItems(stageFlow, stages).map(
    (stage) => ({
      ...stage,
      status: !started && stage.status === "active" ? "pending" : stage.status,
    }),
  );
  const selectedStage = resolveSelectedStage(
    stages,
    stageFlow,
    searchParams?.get("stage") ?? defaultStage,
    started,
  );
  const selectedProgressItem =
    progressItems.find((stage) => stage.inputPool === selectedStage) ??
    progressItems.find((stage) => stage.status === "active") ??
    progressItems[0];

  const groups = useMemo(() => groupStages(progressItems), [progressItems]);

  const finalPodium = scorePoliciesPool
    ? (stagePodiums?.[scorePoliciesPool] ?? []).slice(0, 5)
    : [];

  const focusedPolicyId = useMemo(() => {
    const raw = searchParams?.get(FOCUS_POLICY_QUERY_KEY);
    if (!raw) return null;
    const ids = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return ids[0] ?? null;
  }, [searchParams]);

  const onSelect = (stage: string) => {
    startTransition(() => {
      const nextParams = new URLSearchParams(searchParams?.toString() ?? "");
      nextParams.set("stage", stage);
      nextParams.delete("pool_names");
      nextParams.delete("pool_name");
      nextParams.delete("match_page");
      nextParams.delete("teams_page");
      const query = nextParams.toString();
      router.replace(query ? `${pathname}?${query}` : pathname, {
        scroll: false,
      });
    });
  };

  const onFocusPolicy = useCallback(
    (policyId: string, stagePool?: string) => {
      startTransition(() => {
        const isSame = focusedPolicyId === policyId;
        const next = withFocusedPolicyIds(
          new URLSearchParams(searchParams?.toString() ?? ""),
          isSame ? [] : [policyId],
        );
        // Also select the stage so the chart highlights up to where they reached
        if (stagePool && !isSame) {
          next.set("stage", stagePool);
        }
        const query = next.toString();
        router.replace(query ? `${pathname}?${query}` : pathname, {
          scroll: false,
        });
      });
    },
    [focusedPolicyId, pathname, router, searchParams],
  );

  return (
    <div className="space-y-3 pt-1">
      {/* Vertical stage list */}
      <div className="space-y-0.5">
        {groups.map((group) => (
          <Fragment key={group.label ?? `ungrouped-${group.items[0].index}`}>
            {group.items.map((stage) => {
              const isSelected =
                selectedProgressItem?.inputPool === stage.inputPool;
              const isActive = stage.status === "active";
              const isComplete = stage.status === "complete";
              const isPending = stage.status === "pending";
              const isFinalStage = stage.inputPool === scorePoliciesPool;
              const rawTitle = group.label
                ? stage.title.slice(stage.title.indexOf(":") + 1).trim()
                : stage.title;
              const shortTitle =
                rawTitle.charAt(0).toUpperCase() + rawTitle.slice(1);

              const countStr = formatCount(
                stage.entrantCount,
                stage.entrantLabel.toLowerCase().replace("starting ", ""),
              );
              const pctStr =
                isActive && stage.completionPct > 0
                  ? `${stage.completionPct.toFixed(0)}%`
                  : null;

              // Per-stage: only #1 and #2 (not for final scoring stage)
              const podium = !isFinalStage
                ? stagePodiums?.[stage.inputPool]
                : undefined;

              return (
                <div
                  key={stage.index}
                  className="flex items-baseline gap-1 py-0.5"
                >
                  <button
                    type="button"
                    onClick={() => onSelect(stage.inputPool)}
                    title={stage.description}
                    className={clsx(
                      "inline-flex shrink-0 cursor-pointer items-baseline gap-2 border-0 bg-transparent px-1 text-left text-sm transition-colors",
                      isSelected && "underline decoration-1 underline-offset-4",
                      isSelected ? "font-semibold" : "font-medium",
                      isActive && "text-ink-sage dark:text-ink-sage",
                      isComplete && !isSelected && "text-ink-navy/70",
                      isComplete &&
                        isSelected &&
                        "text-ink-navy dark:text-ink-navy",
                      isPending && "text-foreground-muted",
                      !isSelected &&
                        isActive &&
                        "hover:text-ink-sage dark:hover:text-ink-sage",
                      !isSelected && isPending && "hover:text-foreground",
                      !isSelected &&
                        isComplete &&
                        "hover:text-ink-navy dark:hover:text-ink-navy",
                    )}
                  >
                    <span className="w-3 shrink-0 text-center text-[10px]">
                      {isComplete && (
                        <span className="text-ink-navy dark:text-ink-navy">
                          ✓
                        </span>
                      )}
                      {isActive && (
                        <span className="ink-pulse text-ink-sage dark:text-ink-sage">
                          ●
                        </span>
                      )}
                      {isPending && (
                        <span className="text-foreground-muted">○</span>
                      )}
                    </span>
                    <span>
                      {shortTitle}
                      {countStr && (
                        <span
                          className={clsx(
                            "ml-1 text-xs font-normal",
                            isSelected ? "opacity-70" : "opacity-50",
                          )}
                        >
                          ({countStr}
                          {pctStr && <> · {pctStr}</>}
                          {isActive && (
                            <span className="ink-pulse text-ink-sage dark:text-ink-sage ml-1">
                              Live
                            </span>
                          )}
                          )
                        </span>
                      )}
                    </span>
                  </button>
                  {/* Inline #1 #2 for non-final completed stages */}
                  {podium && podium.length > 0 && (
                    <span className="text-foreground-muted/40 inline-flex items-baseline gap-2.5 text-xs">
                      {podium.slice(0, 2).map((entry) => (
                        <span key={entry.rank} className="whitespace-nowrap">
                          <span className="font-semibold">#{entry.rank}</span>{" "}
                          {formatEntryLabel(entry)}
                        </span>
                      ))}
                    </span>
                  )}
                </div>
              );
            })}
          </Fragment>
        ))}
      </div>

      {/* Standings: Final Standing (left) + Your Standings (right) */}
      {(finalPodium.length > 0 ||
        (userStandings && userStandings.length > 0)) && (
        <div className="border-border grid grid-cols-[2fr_3fr] gap-4 border-t pt-3">
          {/* Final Standing */}
          {finalPodium.length > 0 && (
            <div>
              <div className="text-foreground-muted mb-2 text-[10px] font-semibold tracking-widest uppercase">
                Final Standing
              </div>
              <div className="space-y-1">
                {finalPodium.map((entry, i) => {
                  const isFocused =
                    entry.policyId != null &&
                    focusedPolicyId === entry.policyId;
                  return (
                    <div
                      key={entry.rank}
                      {...(entry.policyId
                        ? {
                            role: "button",
                            tabIndex: 0,
                            onClick: () => onFocusPolicy(entry.policyId!),
                            onKeyDown: (
                              e: React.KeyboardEvent<HTMLDivElement>,
                            ) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                onFocusPolicy(entry.policyId!);
                              }
                            },
                          }
                        : {})}
                      className={clsx(
                        "flex w-full items-baseline gap-2 rounded px-0.5 py-0.5 text-left transition-colors",
                        entry.policyId && "cursor-pointer",
                        isFocused
                          ? "bg-ink-navy/10"
                          : entry.policyId && "hover:bg-ink-navy/5",
                      )}
                    >
                      <span
                        className={clsx(
                          "w-5 shrink-0 text-right font-serif text-sm font-bold",
                          i === 0
                            ? "text-ink-gold"
                            : i === 1
                              ? "text-foreground-muted"
                              : "text-foreground-muted/60",
                        )}
                      >
                        #{entry.rank}
                      </span>
                      {entry.policyId ? (
                        <Link
                          href={policyVersionRoute(entry.policyId)}
                          onClick={(e) => e.stopPropagation()}
                          className={clsx(
                            "ink-link min-w-0 truncate text-sm",
                            i === 0
                              ? "text-foreground font-semibold"
                              : "font-medium",
                          )}
                        >
                          {formatEntryLabel(entry)}
                        </Link>
                      ) : (
                        <span
                          className={clsx(
                            "min-w-0 truncate text-sm",
                            i === 0
                              ? "text-foreground font-semibold"
                              : "font-medium",
                          )}
                        >
                          {formatEntryLabel(entry)}
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Your Standings — clickable to highlight on chart */}
          {userStandings && userStandings.length > 0 && (
            <div>
              <div className="text-foreground-muted mb-2 text-[10px] font-semibold tracking-widest uppercase">
                Your Standings
              </div>
              <div className="ink-scroll-y max-h-32 space-y-1 overflow-y-auto">
                {(() => {
                  const minStageIdx = Math.min(
                    ...userStandings.map((e) => e.stageIndex ?? 0),
                  );
                  const maxStageIdx = Math.max(
                    ...userStandings.map((e) => e.stageIndex ?? 0),
                  );
                  return userStandings.map((entry) => {
                    const isFocused = focusedPolicyId === entry.policyId;
                    // Dim policies stuck at the earliest stage (didn't qualify)
                    const eliminated =
                      minStageIdx < maxStageIdx &&
                      (entry.stageIndex ?? 0) === minStageIdx;
                    return (
                      <div
                        key={entry.policyId}
                        {...(entry.policyId
                          ? {
                              role: "button",
                              tabIndex: 0,
                              onClick: () =>
                                onFocusPolicy(entry.policyId, entry.stagePool),
                              onKeyDown: (
                                e: React.KeyboardEvent<HTMLDivElement>,
                              ) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  onFocusPolicy(
                                    entry.policyId,
                                    entry.stagePool,
                                  );
                                }
                              },
                            }
                          : {})}
                        className={clsx(
                          "flex w-full cursor-pointer items-baseline gap-2 rounded px-0.5 py-0.5 text-left transition-colors",
                          isFocused ? "bg-ink-navy/10" : "hover:bg-ink-navy/5",
                          eliminated && !isFocused && "opacity-40",
                        )}
                      >
                        <span
                          className={clsx(
                            "w-5 shrink-0 text-right font-serif text-sm font-bold",
                            eliminated
                              ? "text-foreground-muted"
                              : "text-ink-navy",
                          )}
                        >
                          #{entry.rank}
                        </span>
                        <span className="min-w-0 truncate text-sm">
                          <Link
                            href={policyVersionRoute(entry.policyId)}
                            onClick={(e) => e.stopPropagation()}
                            className={clsx(
                              "ink-link font-medium",
                              eliminated
                                ? "text-foreground-muted"
                                : "text-foreground",
                            )}
                          >
                            {formatEntryLabel(entry)}
                          </Link>
                          <span className="text-foreground-muted/60 ml-1 text-xs">
                            {entry.stageLabel}
                            {entry.score != null && (
                              <> · {entry.score.toFixed(2)}</>
                            )}
                          </span>
                        </span>
                      </div>
                    );
                  });
                })()}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
