"use client";

import { AppContext } from "@observatory-app/AppContext";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FC, use, useEffect, useMemo, useState } from "react";

import { Dropdown } from "@observatory/components/Dropdown";
import { Select } from "@observatory/components/Select";
import { getDisplayMessage } from "@observatory/lib/error-classification";
import { formatRelativeTime } from "@observatory/utils/datetime";

type LeaderboardSeasonSummary = {
  bestRank: number | null;
  compatVersion: string | null;
  displayName: string;
  id: string;
  isMine: boolean;
  lastSubmittedAt: string | null;
  name: string;
  submittedPolicyCount: number;
  version: number;
};

type LeaderboardSeasonSelectProps = {
  seasons: LeaderboardSeasonSummary[];
  value: string;
  showControls?: boolean;
};

type CompatVersionOption = { value: string; label: string };

const EPISODE_RUNNER_GHCR_URL =
  "https://github.com/orgs/Metta-AI/packages/container/package/episode-runner";

const actionButtonClass =
  "inline-flex cursor-pointer items-center rounded-md border px-2 py-0.75 text-[11px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";
const accentButtonClass = `${actionButtonClass} border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-strong)] hover:border-[var(--accent-strong)] hover:bg-[color:color-mix(in_srgb,var(--accent-soft)_55%,white)]`;
const tertiaryButtonClass = `${actionButtonClass} border-border-strong bg-transparent px-3 py-1 text-sm text-foreground-muted hover:bg-surface-alt hover:text-foreground`;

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

function seasonMetaParts(season: LeaderboardSeasonSummary) {
  if (season.submittedPolicyCount === 0) {
    return ["No policies submitted"];
  }

  const parts: string[] = [];
  if (season.bestRank !== null) {
    parts.push(`Rank #${season.bestRank}`);
  }
  if (season.lastSubmittedAt) {
    parts.push(formatRelativeTime(season.lastSubmittedAt));
  }
  return parts;
}

export const LeaderboardSeasonSelect: FC<LeaderboardSeasonSelectProps> = ({
  seasons,
  value,
  showControls = true,
}) => {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { repo, isSoftmaxTeamMember } = use(AppContext);
  const selectedSeason =
    seasons.find((season) => season.name === value) ?? seasons[0];
  const mine = seasons.filter((season) => season.isMine);
  const all = seasons.filter((season) => !season.isMine);
  const [isRollDialogOpen, setIsRollDialogOpen] = useState(false);
  const [isUpdateCompatDialogOpen, setIsUpdateCompatDialogOpen] =
    useState(false);
  const [compatVersionOptions, setCompatVersionOptions] = useState<
    CompatVersionOption[]
  >([]);
  const [rollCompatVersion, setRollCompatVersion] = useState("");
  const [updateCompatVersion, setUpdateCompatVersion] = useState("");
  const [compatVersionError, setCompatVersionError] = useState<string | null>(
    null,
  );
  const [rollError, setRollError] = useState<string | null>(null);
  const [updateCompatError, setUpdateCompatError] = useState<string | null>(
    null,
  );
  const [isLoadingCompatVersions, setIsLoadingCompatVersions] = useState(false);
  const [isRolling, setIsRolling] = useState(false);
  const [isUpdatingCurrentCompat, setIsUpdatingCurrentCompat] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setIsLoadingCompatVersions(true);
    setCompatVersionError(null);
    repo
      .getAvailableCompatVersions()
      .then((versions) => {
        if (cancelled) return;
        const options = versions.map((version) => ({
          value: version,
          label: version,
        }));
        setCompatVersionOptions(options);
        setRollCompatVersion((current) => {
          if (options.length === 0) return "";
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
        setUpdateCompatVersion((current) => {
          if (options.length === 0) return "";
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setCompatVersionOptions([]);
        setRollCompatVersion("");
        setUpdateCompatVersion("");
        setCompatVersionError(
          error instanceof Error
            ? getDisplayMessage(error)
            : "Failed to load compat versions",
        );
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingCompatVersions(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [repo]);

  useEffect(() => {
    if (isSoftmaxTeamMember) return;
    setIsRollDialogOpen(false);
    setIsUpdateCompatDialogOpen(false);
  }, [isSoftmaxTeamMember]);

  const selectedRollCompatVersion = useMemo(
    () =>
      compatVersionOptions.find(
        (option) => option.value === rollCompatVersion,
      ) ?? null,
    [compatVersionOptions, rollCompatVersion],
  );

  const selectedUpdateCompatVersion = useMemo(
    () =>
      compatVersionOptions.find(
        (option) => option.value === updateCompatVersion,
      ) ?? null,
    [compatVersionOptions, updateCompatVersion],
  );

  const isRollingBusy = isRolling || isLoadingCompatVersions;
  const isUpdatingCompatBusy =
    isUpdatingCurrentCompat || isLoadingCompatVersions;
  const currentCompatVersionLabel = selectedSeason?.compatVersion ?? "none";
  const nextVersion = selectedSeason ? selectedSeason.version + 1 : null;
  const compatGhcrHref = selectedSeason?.compatVersion
    ? `${EPISODE_RUNNER_GHCR_URL}?tag=${encodeURIComponent(`compat-v${selectedSeason.compatVersion}`)}`
    : null;

  const navigateToSeason = (seasonName: string) => {
    const next = new URLSearchParams(searchParams.toString());
    next.set("season", seasonName);
    next.delete("stage");
    next.delete("focus_policy");
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };

  const handleRollSeason = async () => {
    if (!isSoftmaxTeamMember || !selectedSeason?.id) return;
    const compatVersion = rollCompatVersion.trim();
    if (!compatVersion) {
      setRollError("Compat version is required");
      return;
    }
    setIsRolling(true);
    setRollError(null);
    try {
      const newSeason = await repo.rollSeason(selectedSeason.id, compatVersion);
      setIsRollDialogOpen(false);
      navigateToSeason(newSeason.name);
      router.refresh();
    } catch (error: unknown) {
      setRollError(
        error instanceof Error
          ? getDisplayMessage(error)
          : "Failed to roll season",
      );
    } finally {
      setIsRolling(false);
    }
  };

  const handleUpdateCurrentCompatVersion = async () => {
    if (!isSoftmaxTeamMember || !selectedSeason?.id) return;
    const compatVersion = updateCompatVersion.trim();
    if (!compatVersion) {
      setUpdateCompatError("Compat version is required");
      return;
    }
    setIsUpdatingCurrentCompat(true);
    setUpdateCompatError(null);
    try {
      await repo.updateCurrentSeasonCompatVersion(
        selectedSeason.id,
        compatVersion,
      );
      setIsUpdateCompatDialogOpen(false);
      router.refresh();
    } catch (error: unknown) {
      setUpdateCompatError(
        error instanceof Error
          ? getDisplayMessage(error)
          : "Failed to update current season compat version",
      );
    } finally {
      setIsUpdatingCurrentCompat(false);
    }
  };

  return (
    <div className="w-full max-w-[18.5rem] space-y-3">
      {compatVersionError && (
        <div className="text-sm text-red-500">{compatVersionError}</div>
      )}
      <Dropdown
        contentClassName="rounded-xl border-border bg-surface shadow-lg"
        render={({ close }) => (
          <div className="max-h-[28rem] w-[19rem] overflow-y-auto py-1">
            {mine.length > 0 && (
              <div className="px-3 pt-1 pb-1.5">
                <div className="text-foreground-subtle text-[11px] font-semibold tracking-[0.12em] uppercase">
                  My Seasons
                </div>
              </div>
            )}
            {mine.map((season) => (
              <button
                key={season.name}
                type="button"
                onClick={() => {
                  navigateToSeason(season.name);
                  close();
                }}
                className="hover:bg-surface-alt flex w-full cursor-pointer appearance-none flex-col items-start gap-0.5 rounded-none border-0 bg-transparent px-3 py-2 text-left shadow-none transition-colors outline-none"
              >
                <div className="text-foreground text-[0.92rem] leading-tight font-semibold">
                  {season.displayName}
                </div>
                <div
                  className={`flex flex-wrap gap-x-2.5 gap-y-0.5 text-[0.75rem] leading-tight ${season.submittedPolicyCount === 0 ? "text-foreground" : "text-foreground-muted"}`}
                >
                  {seasonMetaParts(season).map((part) => (
                    <span key={part}>{part}</span>
                  ))}
                </div>
              </button>
            ))}
            {all.length > 0 && (
              <div className="px-3 pt-2.5 pb-1.5">
                <div className="text-foreground-subtle text-[11px] font-semibold tracking-[0.12em] uppercase">
                  All Seasons
                </div>
              </div>
            )}
            {all.map((season) => (
              <button
                key={season.name}
                type="button"
                onClick={() => {
                  navigateToSeason(season.name);
                  close();
                }}
                className="hover:bg-surface-alt flex w-full cursor-pointer appearance-none flex-col items-start gap-0.5 rounded-none border-0 bg-transparent px-3 py-2 text-left shadow-none transition-colors outline-none"
              >
                <div className="text-foreground text-[0.92rem] leading-tight font-semibold">
                  {season.displayName}
                </div>
                {season.submittedPolicyCount > 0 ? (
                  <div className="text-foreground-muted flex flex-wrap gap-x-2.5 gap-y-0.5 text-[0.75rem] leading-tight">
                    {seasonMetaParts(season).map((part) => (
                      <span key={part}>{part}</span>
                    ))}
                  </div>
                ) : null}
              </button>
            ))}
          </div>
        )}
      >
        <button
          type="button"
          className="bg-surface border-border hover:border-border-strong flex min-h-[3.1rem] w-full appearance-none items-start justify-between gap-2.5 rounded-xl border px-2.75 py-2.25 text-left shadow-sm transition-colors outline-none"
        >
          <div className="text-foreground text-[0.98rem] leading-tight font-semibold">
            {selectedSeason.displayName}
          </div>
          <div className="text-foreground-muted mt-0.5 shrink-0 self-center">
            <ChevronDown />
          </div>
        </button>
      </Dropdown>
      {showControls && isSoftmaxTeamMember && selectedSeason?.id && (
        <div className="flex flex-wrap items-center gap-2 gap-y-1">
          {selectedSeason.compatVersion && compatGhcrHref && (
            <div className="text-foreground-muted inline-flex items-center gap-1 text-xs">
              Compat version:{" "}
              <span className="text-foreground font-mono">
                {selectedSeason.compatVersion}
              </span>
              <span>
                (
                <a
                  href={compatGhcrHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[var(--accent)] no-underline hover:underline"
                >
                  GHCR
                </a>
                )
              </span>
            </div>
          )}
          <button
            type="button"
            onClick={() => {
              setUpdateCompatError(null);
              setIsUpdateCompatDialogOpen(true);
            }}
            className={accentButtonClass}
            disabled={isUpdatingCompatBusy || compatVersionOptions.length === 0}
          >
            Update compat version
          </button>
          <button
            type="button"
            onClick={() => {
              setRollError(null);
              setIsRollDialogOpen(true);
            }}
            className={accentButtonClass}
            disabled={isRollingBusy || compatVersionOptions.length === 0}
          >
            Make new season
          </button>
        </div>
      )}
      {showControls && isSoftmaxTeamMember && isUpdateCompatDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <h2 className="text-base font-semibold">
              Update current season compat version
            </h2>
            <p className="text-foreground-muted text-sm">
              Current compat version:{" "}
              <span className="font-mono">{currentCompatVersionLabel}</span>
            </p>
            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                Compat version
              </label>
              <Select
                options={compatVersionOptions}
                value={selectedUpdateCompatVersion}
                onChange={(option) =>
                  setUpdateCompatVersion(option?.value ?? "")
                }
                size="sm"
                isSearchable={false}
                placeholder={
                  isLoadingCompatVersions
                    ? "Loading compat versions..."
                    : "Select compat version..."
                }
                instanceId="leaderboard-update-compat-version-select"
                isDisabled={
                  isUpdatingCompatBusy || compatVersionOptions.length === 0
                }
              />
            </div>
            {updateCompatError && (
              <p className="text-xs text-red-600">{updateCompatError}</p>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  if (!isUpdatingCurrentCompat) {
                    setIsUpdateCompatDialogOpen(false);
                  }
                }}
                className={tertiaryButtonClass}
                disabled={isUpdatingCurrentCompat}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleUpdateCurrentCompatVersion}
                className={`${accentButtonClass} px-3 py-1 text-sm`}
                disabled={
                  isUpdatingCompatBusy ||
                  !updateCompatVersion.trim() ||
                  compatVersionOptions.length === 0
                }
              >
                {isUpdatingCurrentCompat ? "Updating..." : "Update compat"}
              </button>
            </div>
          </div>
        </div>
      )}
      {showControls && isSoftmaxTeamMember && isRollDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <h2 className="text-base font-semibold">
              {nextVersion === null
                ? "Make new season"
                : `Make new season (v${nextVersion})`}
            </h2>
            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                Compat version
              </label>
              <Select
                options={compatVersionOptions}
                value={selectedRollCompatVersion}
                onChange={(option) => setRollCompatVersion(option?.value ?? "")}
                size="sm"
                isSearchable={false}
                placeholder={
                  isLoadingCompatVersions
                    ? "Loading compat versions..."
                    : "Select compat version..."
                }
                instanceId="leaderboard-roll-compat-version-select"
                isDisabled={isRollingBusy || compatVersionOptions.length === 0}
              />
            </div>
            {rollError && <p className="text-xs text-red-600">{rollError}</p>}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  if (!isRolling) {
                    setIsRollDialogOpen(false);
                  }
                }}
                className={tertiaryButtonClass}
                disabled={isRolling}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRollSeason}
                className={`${accentButtonClass} px-3 py-1 text-sm`}
                disabled={
                  isRollingBusy ||
                  !rollCompatVersion.trim() ||
                  compatVersionOptions.length === 0
                }
              >
                {isRolling ? "Creating..." : "Make new season"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const LeaderboardSeasonAdminControls: FC<{
  season: LeaderboardSeasonSummary | undefined;
}> = ({ season }) => {
  const { repo, isSoftmaxTeamMember } = use(AppContext);
  const router = useRouter();
  const [isRollDialogOpen, setIsRollDialogOpen] = useState(false);
  const [isUpdateCompatDialogOpen, setIsUpdateCompatDialogOpen] =
    useState(false);
  const [compatVersionOptions, setCompatVersionOptions] = useState<
    CompatVersionOption[]
  >([]);
  const [rollCompatVersion, setRollCompatVersion] = useState("");
  const [updateCompatVersion, setUpdateCompatVersion] = useState("");
  const [compatVersionError, setCompatVersionError] = useState<string | null>(
    null,
  );
  const [rollError, setRollError] = useState<string | null>(null);
  const [updateCompatError, setUpdateCompatError] = useState<string | null>(
    null,
  );
  const [isLoadingCompatVersions, setIsLoadingCompatVersions] = useState(false);
  const [isRolling, setIsRolling] = useState(false);
  const [isUpdatingCurrentCompat, setIsUpdatingCurrentCompat] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setIsLoadingCompatVersions(true);
    setCompatVersionError(null);
    repo
      .getAvailableCompatVersions()
      .then((versions) => {
        if (cancelled) return;
        const options = versions.map((version) => ({
          value: version,
          label: version,
        }));
        setCompatVersionOptions(options);
        setRollCompatVersion((current) => {
          if (options.length === 0) return "";
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
        setUpdateCompatVersion((current) => {
          if (options.length === 0) return "";
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setCompatVersionOptions([]);
        setRollCompatVersion("");
        setUpdateCompatVersion("");
        setCompatVersionError(
          error instanceof Error
            ? getDisplayMessage(error)
            : "Failed to load compat versions",
        );
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingCompatVersions(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [repo]);

  useEffect(() => {
    if (isSoftmaxTeamMember) return;
    setIsRollDialogOpen(false);
    setIsUpdateCompatDialogOpen(false);
  }, [isSoftmaxTeamMember]);

  const selectedRollCompatVersion = useMemo(
    () =>
      compatVersionOptions.find(
        (option) => option.value === rollCompatVersion,
      ) ?? null,
    [compatVersionOptions, rollCompatVersion],
  );

  const selectedUpdateCompatVersion = useMemo(
    () =>
      compatVersionOptions.find(
        (option) => option.value === updateCompatVersion,
      ) ?? null,
    [compatVersionOptions, updateCompatVersion],
  );

  if (!season || !isSoftmaxTeamMember) {
    return compatVersionError ? (
      <div className="text-sm text-red-500">{compatVersionError}</div>
    ) : null;
  }

  const isRollingBusy = isRolling || isLoadingCompatVersions;
  const isUpdatingCompatBusy =
    isUpdatingCurrentCompat || isLoadingCompatVersions;
  const currentCompatVersionLabel = season.compatVersion ?? "none";
  const nextVersion = season.version + 1;
  const compatGhcrHref = season.compatVersion
    ? `${EPISODE_RUNNER_GHCR_URL}?tag=${encodeURIComponent(`compat-v${season.compatVersion}`)}`
    : null;

  const handleRollSeason = async () => {
    const compatVersion = rollCompatVersion.trim();
    if (!compatVersion) {
      setRollError("Compat version is required");
      return;
    }
    setIsRolling(true);
    setRollError(null);
    try {
      await repo.rollSeason(season.id, compatVersion);
      setIsRollDialogOpen(false);
      router.refresh();
    } catch (error: unknown) {
      setRollError(
        error instanceof Error
          ? getDisplayMessage(error)
          : "Failed to roll season",
      );
    } finally {
      setIsRolling(false);
    }
  };

  const handleUpdateCurrentCompatVersion = async () => {
    const compatVersion = updateCompatVersion.trim();
    if (!compatVersion) {
      setUpdateCompatError("Compat version is required");
      return;
    }
    setIsUpdatingCurrentCompat(true);
    setUpdateCompatError(null);
    try {
      await repo.updateCurrentSeasonCompatVersion(season.id, compatVersion);
      setIsUpdateCompatDialogOpen(false);
      router.refresh();
    } catch (error: unknown) {
      setUpdateCompatError(
        error instanceof Error
          ? getDisplayMessage(error)
          : "Failed to update current season compat version",
      );
    } finally {
      setIsUpdatingCurrentCompat(false);
    }
  };

  return (
    <>
      {compatVersionError && (
        <div className="text-sm text-red-500">{compatVersionError}</div>
      )}
      <div className="flex flex-wrap items-center gap-2 gap-y-1">
        {season.compatVersion && compatGhcrHref && (
          <div className="text-foreground-muted inline-flex items-center gap-1 text-xs">
            Compat version:{" "}
            <span className="text-foreground font-mono">
              {season.compatVersion}
            </span>
            <span>
              (
              <a
                href={compatGhcrHref}
                target="_blank"
                rel="noopener noreferrer"
                className="text-[var(--accent)] no-underline hover:underline"
              >
                GHCR
              </a>
              )
            </span>
          </div>
        )}
        <button
          type="button"
          onClick={() => {
            setUpdateCompatError(null);
            setIsUpdateCompatDialogOpen(true);
          }}
          className={accentButtonClass}
          disabled={isUpdatingCompatBusy || compatVersionOptions.length === 0}
        >
          Update compat version
        </button>
        <button
          type="button"
          onClick={() => {
            setRollError(null);
            setIsRollDialogOpen(true);
          }}
          className={accentButtonClass}
          disabled={isRollingBusy || compatVersionOptions.length === 0}
        >
          Make new season
        </button>
      </div>
      {isUpdateCompatDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <h2 className="text-base font-semibold">
              Update current season compat version
            </h2>
            <p className="text-foreground-muted text-sm">
              Current compat version:{" "}
              <span className="font-mono">{currentCompatVersionLabel}</span>
            </p>
            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                Compat version
              </label>
              <Select
                options={compatVersionOptions}
                value={selectedUpdateCompatVersion}
                onChange={(option) =>
                  setUpdateCompatVersion(option?.value ?? "")
                }
                size="sm"
                isSearchable={false}
                placeholder={
                  isLoadingCompatVersions
                    ? "Loading compat versions..."
                    : "Select compat version..."
                }
                instanceId="leaderboard-update-compat-version-select"
                isDisabled={
                  isUpdatingCompatBusy || compatVersionOptions.length === 0
                }
              />
            </div>
            {updateCompatError && (
              <p className="text-xs text-red-600">{updateCompatError}</p>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  if (!isUpdatingCurrentCompat) {
                    setIsUpdateCompatDialogOpen(false);
                  }
                }}
                className={tertiaryButtonClass}
                disabled={isUpdatingCurrentCompat}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleUpdateCurrentCompatVersion}
                className={`${accentButtonClass} px-3 py-1 text-sm`}
                disabled={
                  isUpdatingCompatBusy ||
                  !updateCompatVersion.trim() ||
                  compatVersionOptions.length === 0
                }
              >
                {isUpdatingCurrentCompat ? "Updating..." : "Update compat"}
              </button>
            </div>
          </div>
        </div>
      )}
      {isRollDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <h2 className="text-base font-semibold">
              Make new season (v{nextVersion})
            </h2>
            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                Compat version
              </label>
              <Select
                options={compatVersionOptions}
                value={selectedRollCompatVersion}
                onChange={(option) => setRollCompatVersion(option?.value ?? "")}
                size="sm"
                isSearchable={false}
                placeholder={
                  isLoadingCompatVersions
                    ? "Loading compat versions..."
                    : "Select compat version..."
                }
                instanceId="leaderboard-roll-compat-version-select"
                isDisabled={isRollingBusy || compatVersionOptions.length === 0}
              />
            </div>
            {rollError && <p className="text-xs text-red-600">{rollError}</p>}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  if (!isRolling) {
                    setIsRollDialogOpen(false);
                  }
                }}
                className={tertiaryButtonClass}
                disabled={isRolling}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRollSeason}
                className={`${accentButtonClass} px-3 py-1 text-sm`}
                disabled={
                  isRollingBusy ||
                  !rollCompatVersion.trim() ||
                  compatVersionOptions.length === 0
                }
              >
                {isRolling ? "Creating..." : "Make new season"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
