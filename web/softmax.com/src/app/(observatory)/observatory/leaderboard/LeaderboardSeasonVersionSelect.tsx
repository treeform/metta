"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FC } from "react";

import { Dropdown } from "@observatory/components/Dropdown";

type LeaderboardSeasonVersionSelectProps = {
  seasonName: string;
  value: number | null;
  versions: Array<{
    canonical: boolean;
    label: string;
    value: number;
  }>;
};

function formatSeasonRef(
  seasonName: string,
  version: number,
  canonical: boolean,
) {
  return canonical ? seasonName : `${seasonName}:v${version}`;
}

const ChevronDown: FC = () => (
  <svg
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    strokeWidth={2}
    strokeLinecap="round"
    strokeLinejoin="round"
    className="h-4 w-4"
  >
    <path d="M4 6l4 4 4-4" />
  </svg>
);

export const LeaderboardSeasonVersionSelect: FC<
  LeaderboardSeasonVersionSelectProps
> = ({ seasonName, value, versions }) => {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedVersion =
    versions.find((version) => version.value === value) ??
    versions.find((version) => version.canonical) ??
    versions[0];

  if (!selectedVersion || versions.length <= 1) {
    return null;
  }

  return (
    <div className="w-full max-w-[10.75rem]">
      <Dropdown
        contentClassName="rounded-xl border-border bg-surface shadow-lg"
        render={({ close }) => (
          <div className="max-h-[20rem] w-[14.5rem] overflow-y-auto py-1">
            {versions.map((version) => (
              <button
                key={version.value}
                type="button"
                onClick={() => {
                  const next = new URLSearchParams(searchParams.toString());
                  next.set(
                    "season",
                    formatSeasonRef(
                      seasonName,
                      version.value,
                      version.canonical,
                    ),
                  );
                  next.delete("stage");
                  next.delete("focus_policy");
                  router.replace(`${pathname}?${next.toString()}`, {
                    scroll: false,
                  });
                  close();
                }}
                className="hover:bg-surface-alt flex w-full cursor-pointer appearance-none flex-col items-start gap-0.5 rounded-none border-0 bg-transparent px-3 py-2 text-left shadow-none transition-colors outline-none"
              >
                <div className="text-foreground text-[0.86rem] leading-tight font-normal">
                  {version.label}
                </div>
              </button>
            ))}
          </div>
        )}
      >
        <button
          type="button"
          className="bg-surface border-border hover:border-border-strong flex min-h-[3.1rem] w-full appearance-none items-start justify-between gap-2.5 rounded-xl border px-2.75 py-2.25 text-left shadow-sm transition-colors outline-none"
        >
          <div className="space-y-0.5">
            <div className="text-foreground text-[0.98rem] leading-tight font-semibold">
              Version
            </div>
            <div className="text-foreground text-[0.75rem] leading-tight">
              {selectedVersion.label}
            </div>
          </div>
          <div className="text-foreground-muted mt-0.5 shrink-0 self-center">
            <ChevronDown />
          </div>
        </button>
      </Dropdown>
    </div>
  );
};
