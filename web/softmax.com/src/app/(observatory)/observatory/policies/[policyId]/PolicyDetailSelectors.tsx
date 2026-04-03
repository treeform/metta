"use client";

import { useRouter } from "next/navigation";
import { FC } from "react";

import { Select } from "@observatory/components/Select";

type Option = {
  value: string;
  label: string;
  href?: string;
};

type SharedProps = {
  seasons: Option[];
  selectedSeasonName: string | null;
  selectedVersionId: string;
  versions: Option[];
};

export const PolicyVersionSelector: FC<
  Pick<SharedProps, "versions" | "selectedVersionId">
> = ({ versions, selectedVersionId }) => {
  const router = useRouter();

  return (
    <Select<Option>
      instanceId="policy-version-selector"
      value={
        versions.find((option) => option.value === selectedVersionId) ?? null
      }
      onChange={(option) => {
        if (!option) return;
        if (!option.href) return;
        router.push(option.href);
      }}
      options={versions}
      isSearchable={false}
      size="sm"
    />
  );
};

export const PolicySeasonSelector: FC<
  Pick<SharedProps, "seasons" | "selectedSeasonName"> & {
    onSeasonChange: (seasonName: string | null) => void;
  }
> = ({ seasons, selectedSeasonName, onSeasonChange }) => {
  const selectedSeason =
    seasons.find((option) => option.value === selectedSeasonName) ?? null;

  if (!selectedSeason) {
    return (
      <div className="w-full max-w-xs">
        <div className="text-foreground-muted mb-1 text-xs font-semibold tracking-wide">
          Season
        </div>
        <div className="bg-surface border-border rounded-lg border px-3 py-2 text-sm">
          Not submitted to any season
        </div>
      </div>
    );
  }

  return (
    <div className="w-full max-w-xs">
      <div className="text-foreground-muted mb-1 text-xs font-semibold tracking-wide">
        Season
      </div>
      <Select<Option>
        instanceId="policy-season-selector"
        value={selectedSeason}
        onChange={(option) => onSeasonChange(option?.value ?? null)}
        options={seasons}
        isSearchable={false}
        size="sm"
      />
    </div>
  );
};
