"use client";
import clsx from "clsx";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { FC, PropsWithChildren } from "react";

export type LinkTab = {
  id: string;
  label: string;
  href: string;
  isActive?: boolean;
  allowedStageKinds?: string[];
};

type LinkTabsProps = PropsWithChildren<{
  tabs: LinkTab[];
  stageKindsByPool?: Record<string, string>;
  defaultStage?: string | null;
}>;

export const LinkTabs: FC<LinkTabsProps> = ({
  tabs,
  stageKindsByPool,
  defaultStage,
}) => {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requestedStage = searchParams?.get("stage");
  const hasRequestedStageKind = !!(
    requestedStage && stageKindsByPool?.[requestedStage]
  );
  const selectedStage = hasRequestedStageKind
    ? requestedStage
    : (defaultStage ?? requestedStage ?? null);
  const selectedStageKind =
    selectedStage && stageKindsByPool ? stageKindsByPool[selectedStage] : null;

  const visibleTabs = tabs.filter((tab) => {
    if (!tab.allowedStageKinds || tab.allowedStageKinds.length === 0)
      return true;
    if (!selectedStageKind) return false;
    return tab.allowedStageKinds.includes(selectedStageKind);
  });

  if (selectedStageKind === "sample_teams") {
    return null;
  }

  const hrefWithStage = (href: string): string => {
    const [path, query = ""] = href.split("?");
    const nextParams = new URLSearchParams(query);
    if (selectedStage) nextParams.set("stage", selectedStage);
    // Preserve focus_policy when navigating back to the players tab
    const focusPolicy = searchParams?.get("focus_policy");
    if (focusPolicy !== null && path.endsWith("/players")) {
      nextParams.set("focus_policy", focusPolicy);
    }
    const nextQuery = nextParams.toString();
    return nextQuery ? `${path}?${nextQuery}` : path;
  };

  return (
    <div className="flex gap-2">
      {visibleTabs.map((tab) => (
        <Link
          key={tab.id}
          href={hrefWithStage(tab.href)}
          className={clsx(
            "rounded-full border px-4 py-2 text-sm font-medium no-underline",
            pathname === tab.href.split("?")[0]
              ? "border-accent bg-accent-soft text-accent-strong"
              : "border-border-strong text-foreground-subtle hover:bg-surface-alt hover:text-foreground border",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </div>
  );
};
