"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FC } from "react";

import { Dropdown } from "@observatory/components/Dropdown";
import { Select } from "@observatory/components/Select";

type Option = {
  value: string;
  label: string;
};

type SharedProps = {
  seasons: Option[];
  selectedSeasonName: string | null;
  selectedVersionId: string;
  versions: Option[];
};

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

function useUpdateSearchParams() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();

  return (updates: { versionId?: string | null; season?: string | null }) => {
    const nextParams = new URLSearchParams(searchParams.toString());
    if (updates.versionId === null) {
      nextParams.delete("versionId");
    } else if (updates.versionId !== undefined) {
      nextParams.set("versionId", updates.versionId);
    }

    if (updates.season === null) {
      nextParams.delete("season");
    } else if (updates.season !== undefined) {
      nextParams.set("season", updates.season);
    }

    const query = nextParams.toString();
    router.push(query ? `${pathname}?${query}` : pathname);
  };
}

export const PolicyVersionSelector: FC<
  Pick<SharedProps, "versions" | "selectedVersionId">
> = ({ versions, selectedVersionId }) => {
  const updateSearchParams = useUpdateSearchParams();

  return (
    <Select<Option>
      instanceId="policy-version-selector"
      value={
        versions.find((option) => option.value === selectedVersionId) ?? null
      }
      onChange={(option) => {
        if (!option) return;
        updateSearchParams({ versionId: option.value });
      }}
      options={versions}
      isSearchable={false}
      size="sm"
    />
  );
};

export const PolicySeasonSelector: FC<
  Pick<SharedProps, "seasons" | "selectedSeasonName">
> = ({ seasons, selectedSeasonName }) => {
  const updateSearchParams = useUpdateSearchParams();
  const selectedSeason =
    seasons.find((option) => option.value === selectedSeasonName) ?? null;

  if (!selectedSeason) {
    return (
      <div className="w-full max-w-md">
        <div className="text-foreground-muted mb-1 text-xs font-semibold tracking-wide uppercase">
          Season
        </div>
        <div className="bg-surface border-border rounded-xl border px-4 py-4 text-sm">
          Not submitted to any season
        </div>
      </div>
    );
  }

  return (
    <div className="w-full max-w-md">
      <div className="text-foreground-muted mb-1 text-xs font-semibold tracking-wide uppercase">
        Season
      </div>
      <Dropdown
        render={({ close }) => (
          <div className="max-h-[24rem] w-[24rem] overflow-y-auto py-2">
            {seasons.map((season) => (
              <button
                key={season.value}
                type="button"
                onClick={() => {
                  updateSearchParams({ season: season.value });
                  close();
                }}
                className="hover:bg-surface-alt flex w-full cursor-pointer flex-col items-start gap-1 px-3 py-3 text-left transition-colors"
              >
                <div className="text-foreground text-sm font-semibold">
                  {season.label}
                </div>
              </button>
            ))}
          </div>
        )}
      >
        <button
          type="button"
          className="bg-surface border-border hover:border-border-strong flex w-full items-start justify-between gap-4 rounded-xl border px-4 py-4 text-left shadow-sm transition-colors"
        >
          <div className="space-y-2">
            <div className="text-foreground text-lg font-semibold">
              {selectedSeason.label}
            </div>
          </div>
          <div className="text-foreground-muted mt-1 shrink-0">
            <ChevronDown />
          </div>
        </button>
      </Dropdown>
    </div>
  );
};
