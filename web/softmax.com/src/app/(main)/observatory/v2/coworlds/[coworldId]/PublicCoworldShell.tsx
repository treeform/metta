"use client";

import Link from "next/link";
import clsx from "clsx";

import { CoworldDetail } from "@/app/(observatory)/observatory/v2/details/CoworldDetail";
import {
  NavIcon,
  type NavIconName,
} from "@/app/(observatory)/observatory/v2/components/primitives";

type NavTab = {
  key: string;
  label: string;
  icon: NavIconName;
  href: string;
};

const NAV_TABS: NavTab[] = [
  { key: "you", label: "You", icon: "you", href: "/observatory/v2#tab=you" },
  {
    key: "leagues",
    label: "Leagues",
    icon: "leagues",
    href: "/observatory/v2#tab=leagues",
  },
  {
    key: "episode-requests",
    label: "XP Requests",
    icon: "xp",
    href: "/observatory/v2#tab=episode-requests",
  },
  {
    key: "uploads",
    label: "Uploads",
    icon: "worlds",
    href: "/observatory/v2#tab=uploads",
  },
];

const ACTIVE_TAB = "uploads";

export function PublicCoworldShell({ coworldId }: { coworldId: string }) {
  return (
    <div className="observatory-v2 flex min-h-screen bg-[var(--bg)] text-[var(--fg)]">
      <aside className="hidden w-[208px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] md:flex">
        <div className="flex flex-1 flex-col gap-[2px] overflow-y-auto px-2 py-2">
          {NAV_TABS.map((tab) => {
            const active = tab.key === ACTIVE_TAB;
            return (
              <Link
                key={tab.key}
                href={tab.href}
                className={clsx(
                  "navitem flex w-full items-center gap-2.5 rounded-[3px] px-3 py-1.5 text-left text-[12.5px] transition-colors",
                  active
                    ? "navitem-active font-semibold text-[var(--fg)]"
                    : "text-[var(--fg-muted)]",
                )}
              >
                <span
                  className={clsx(
                    "flex w-4 justify-center",
                    active
                      ? "text-[var(--accent-strong)]"
                      : "text-[var(--fg-subtle)]",
                  )}
                >
                  <NavIcon name={tab.icon} />
                </span>
                <span className="flex-1">{tab.label}</span>
              </Link>
            );
          })}
        </div>
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)]">
        <div className="mx-auto max-w-[1280px] space-y-6 px-8 py-8">
          <CoworldDetail
            coworldId={coworldId}
            breadcrumbPrefix={[
              { label: "Observatory", onClick: navigateTo("/observatory/v2") },
              {
                label: "Uploads",
                onClick: navigateTo("/observatory/v2#tab=uploads"),
              },
            ]}
          />
        </div>
      </main>
    </div>
  );
}

function navigateTo(href: string): () => void {
  return () => {
    window.location.href = href;
  };
}
