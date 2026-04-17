"use client";

import clsx from "clsx";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FC, Fragment, useMemo, useTransition } from "react";

import type { ProgressResponse, StageStats } from "@observatory/lib/api";
import {
  buildStageProgressItems,
  type StageProgressItem,
} from "@observatory/lib/tournament/viewModels";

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
};

function formatEntryLabel(entry: PodiumEntry): string {
  const name = entry.name ?? "?";
  return entry.version != null ? `${name}:v${entry.version}` : name;
}

export const StageProgress: FC<{
  stageFlow: ProgressStage[];
  stages: StageStats[];
  defaultStage: string;
  started: boolean;
  stagePodiums?: Record<string, PodiumEntry[]>;
  scorePoliciesPool?: string;
}> = ({
  stageFlow,
  stages,
  defaultStage,
  started,
  stagePodiums,
  scorePoliciesPool,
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
    ? (stagePodiums?.[scorePoliciesPool] ?? [])
    : [];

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

      {/* Final podium — full visual treatment */}
      {finalPodium.length > 0 && (
        <div className="border-border border-t pt-3">
          <div className="text-foreground-muted mb-2 text-[10px] font-semibold tracking-widest uppercase">
            Final Standing
          </div>
          <div className="space-y-1">
            {finalPodium.map((entry, i) => (
              <div key={entry.rank} className="flex items-baseline gap-2">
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
                <span
                  className={clsx(
                    "text-sm",
                    i === 0 ? "text-foreground font-semibold" : "font-medium",
                  )}
                >
                  {formatEntryLabel(entry)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
