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

const ChevronRight: FC<{ className?: string }> = ({ className }) => (
  <svg
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    strokeWidth={2}
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
  >
    <path d="M6 4l4 4-4 4" />
  </svg>
);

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

export const StageProgress: FC<{
  stageFlow: ProgressStage[];
  stages: StageStats[];
  defaultStage: string;
  started: boolean;
}> = ({ stageFlow, stages, defaultStage, started }) => {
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

  const formatCount = (count: number | null) =>
    count === null ? "—" : count.toLocaleString();
  const formatMatchCount = (stage: { status: string; matchCount: number }) =>
    stage.status === "pending" ? "—" : stage.matchCount.toLocaleString();

  return (
    <div className="border-border space-y-3 rounded-md border px-3 py-2">
      <div className="overflow-x-auto pb-1">
        <div className="space-y-1">
          <div className="flex items-end gap-2">
            {groups.map((group, gi) => (
              <Fragment
                key={group.label ?? `ungrouped-${group.items[0].index}`}
              >
                {gi > 0 && <div className="w-3.5 shrink-0" />}
                <div className="flex shrink-0 gap-1">
                  {group.items.map((item, idx) => (
                    <Fragment key={item.index}>
                      {idx > 0 && <div className="w-3 shrink-0" />}
                      <div className="w-[5.75rem] shrink-0">
                        {idx === 0 && group.label && (
                          <div className="text-foreground-subtle mb-1 px-1 text-[10px] font-semibold tracking-wide uppercase">
                            {group.label}
                          </div>
                        )}
                      </div>
                    </Fragment>
                  ))}
                </div>
              </Fragment>
            ))}
          </div>
          <div className="flex items-center gap-2">
            {groups.map((group, gi) => (
              <Fragment
                key={group.label ?? `ungrouped-${group.items[0].index}`}
              >
                {gi > 0 && (
                  <div
                    aria-hidden="true"
                    className="text-foreground-muted shrink-0 select-none"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </div>
                )}
                <div className="flex shrink-0 items-center gap-1">
                  {group.items.map((stage, idx) => {
                    const isPending = stage.status === "pending";
                    const isSelected =
                      selectedProgressItem?.inputPool === stage.inputPool;
                    const rawTitle = group.label
                      ? stage.title.slice(stage.title.indexOf(":") + 1).trim()
                      : stage.title;
                    const shortTitle =
                      rawTitle.charAt(0).toUpperCase() + rawTitle.slice(1);
                    const selectedRingClass = !isSelected
                      ? "opacity-70 hover:opacity-100"
                      : "opacity-100 shadow-none";
                    const toneClass = isSelected
                      ? stage.status === "active"
                        ? "border-2 border-border-strong bg-green-100 text-green-950 dark:bg-green-500/25 dark:text-green-100"
                        : stage.status === "complete"
                          ? "border-2 border-border-strong bg-blue-100 text-blue-950 dark:bg-blue-500/25 dark:text-blue-100"
                          : "border-2 border-border-strong bg-surface-alt text-foreground"
                      : stage.status === "active"
                        ? "border-green-900/60 bg-green-950/15 text-foreground-muted hover:border-green-700 hover:bg-green-950/25 hover:text-foreground"
                        : stage.status === "complete"
                          ? "border-blue-900/60 bg-blue-950/15 text-foreground-muted hover:border-blue-700 hover:bg-blue-950/25 hover:text-foreground"
                          : "border-border bg-surface text-foreground-muted hover:bg-surface-alt hover:text-foreground";
                    const statusLabel =
                      stage.status === "active"
                        ? "active"
                        : !started && isSelected
                          ? "not started"
                          : null;
                    return (
                      <Fragment key={stage.index}>
                        {idx > 0 && (
                          <div
                            aria-hidden="true"
                            className="text-foreground-muted shrink-0 select-none"
                          >
                            <ChevronRight className="h-3 w-3" />
                          </div>
                        )}
                        <div className="w-[5.75rem] shrink-0">
                          <button
                            type="button"
                            onClick={() => onSelect(stage.inputPool)}
                            title={`${stage.index}. ${stage.title}`}
                            className={clsx(
                              "min-h-[2.5rem] w-full rounded-md border px-2 py-1.5 text-left transition-[background-color,border-color,opacity,box-shadow]",
                              "cursor-pointer",
                              isPending ? "saturate-75" : "",
                              selectedRingClass,
                              toneClass,
                            )}
                          >
                            <div className="flex items-start gap-1.5">
                              <span className="bg-surface-alt text-foreground-muted rounded px-1 py-0.5 text-[10px] font-semibold">
                                {stage.index}
                              </span>
                              <div className="text-[11px] leading-4 font-semibold break-words whitespace-normal">
                                {shortTitle}
                              </div>
                            </div>
                          </button>
                          {statusLabel && (
                            <div className="mt-1">
                              <span
                                className={clsx(
                                  "pointer-events-none rounded px-1.5 py-0.5 text-[10px] font-medium select-none",
                                  statusLabel === "active"
                                    ? "bg-green-200 text-green-900 dark:bg-green-900 dark:text-green-100"
                                    : "bg-surface-alt text-foreground-muted",
                                )}
                              >
                                {statusLabel}
                              </span>
                            </div>
                          )}
                        </div>
                      </Fragment>
                    );
                  })}
                </div>
              </Fragment>
            ))}
          </div>
        </div>
      </div>
      {selectedProgressItem && (
        <div className="px-1">
          <div className="text-foreground-muted text-sm">
            {selectedProgressItem.description}
          </div>
          <div className="text-foreground-muted mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
            {selectedProgressItem.showMatchCount && (
              <span>
                <span className="text-foreground-subtle">Matches:</span>{" "}
                {formatMatchCount(selectedProgressItem)}
              </span>
            )}
            <span>
              <span className="text-foreground-subtle">
                {selectedProgressItem.entrantLabel}:
              </span>{" "}
              {formatCount(selectedProgressItem.entrantCount)}
            </span>
            <span>
              <span className="text-foreground-subtle">
                {selectedProgressItem.exitLabel}:
              </span>{" "}
              {formatCount(selectedProgressItem.exitCount)}
            </span>
            {selectedProgressItem.status === "active" && (
              <span>
                <span className="text-foreground-subtle">Completion:</span>{" "}
                {selectedProgressItem.completionPct.toFixed(0)}%
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
