"use client";

import {
  usePathname,
  useRouter,
  useSelectedLayoutSegment,
} from "next/navigation";
import {
  FloatingFocusManager,
  useDismiss,
  useFloating,
  useInteractions,
  useRole,
} from "@floating-ui/react";
import { FC, use, useEffect, useMemo, useRef, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { Select } from "@observatory/components/Select";
import type {
  SeasonDetail,
  SeasonSummary,
  SeasonVersionInfo,
} from "@observatory/lib/api";
import { getDisplayMessage } from "@observatory/lib/error-classification";
import { seasonRoute } from "@observatory/lib/routes";
import {
  type SeasonTabMode,
  seasonTabModeForTournamentType,
} from "@observatory/lib/tournament/tabMode";
import { parseDatetime } from "@observatory/utils/datetime";

import { SeasonAdminBox } from "./[seasonName]/SeasonAdminBox";

type SeasonOption = { value: string; label: string };
type VersionOption = { value: number; label: string; canonical: boolean };
type CompatVersionOption = { value: string; label: string };

const parseSeasonRef = (seasonRef: string | null) => {
  if (!seasonRef) {
    return { name: null, version: null };
  }
  const vIdx = seasonRef.lastIndexOf(":v");
  if (vIdx > 0) {
    const name = seasonRef.slice(0, vIdx);
    const version = Number(seasonRef.slice(vIdx + 2));
    if (Number.isFinite(version)) {
      return { name, version };
    }
  }
  const colonIdx = seasonRef.lastIndexOf(":");
  if (colonIdx > 0) {
    const name = seasonRef.slice(0, colonIdx);
    const version = Number(seasonRef.slice(colonIdx + 1));
    if (Number.isFinite(version)) {
      return { name, version };
    }
  }
  return { name: seasonRef, version: null };
};

const formatSeasonRef = (
  name: string,
  version: number | null,
  canonical: boolean,
) => (version && !canonical ? `${name}:v${version}` : name);

const formatSeasonVersionLabel = (version: SeasonVersionInfo): string => {
  const createdAt = parseDatetime(version.created_at);
  if (!createdAt) {
    return `Season ${version.version}`;
  }

  const dateLabel = createdAt.toLocaleDateString(undefined, {
    weekday: "long",
    month: "short",
    day: "numeric",
  });
  const timeLabel = createdAt
    .toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
    .toLowerCase();
  const seasonLabel = `${dateLabel}, ${timeLabel} season`;
  return seasonLabel;
};

export const SeasonSelect: FC<{ seasons: SeasonSummary[] }> = ({
  seasons: allSeasons,
}) => {
  const segmentRef = useSelectedLayoutSegment();
  const pathname = usePathname();
  const { repo, isSoftmaxAdmin, isSoftmaxTeamMember } = use(AppContext);

  // useSelectedLayoutSegment can return null during client-side navigation
  // with the freeplay→tournament rewrite. Derive from pathname as fallback.
  const seasonRef = useMemo(() => {
    if (segmentRef) return segmentRef;
    const match = pathname.match(
      /\/observatory\/(?:freeplay|tournament)\/([^/]+)/,
    );
    return match ? match[1] : null;
  }, [segmentRef, pathname]);

  const seasons = useMemo(
    () =>
      isSoftmaxTeamMember ? allSeasons : allSeasons.filter((s) => s.public),
    [allSeasons, isSoftmaxTeamMember],
  );
  const [rollError, setRollError] = useState<string | null>(null);
  const [updateCompatError, setUpdateCompatError] = useState<string | null>(
    null,
  );
  const [compatVersionError, setCompatVersionError] = useState<string | null>(
    null,
  );
  const [isRolling, setIsRolling] = useState(false);
  const [isUpdatingCurrentCompat, setIsUpdatingCurrentCompat] = useState(false);
  const [rollCompatVersion, setRollCompatVersion] = useState("");
  const [updateCompatVersion, setUpdateCompatVersion] = useState("");
  const [compatVersionOptions, setCompatVersionOptions] = useState<
    CompatVersionOption[]
  >([]);
  const [selectedSeasonOverride, setSelectedSeasonOverride] =
    useState<SeasonSummary | null>(null);
  const [isLoadingCompatVersions, setIsLoadingCompatVersions] = useState(false);
  const [isInternalActionsOpen, setIsInternalActionsOpen] = useState(false);

  const decodedSeasonRef = useMemo(() => {
    if (!seasonRef) {
      return null;
    }
    try {
      return decodeURIComponent(seasonRef);
    } catch {
      return seasonRef;
    }
  }, [seasonRef]);

  const { name: selectedSeasonName, version: selectedSeasonVersion } = useMemo(
    () => parseSeasonRef(decodedSeasonRef),
    [decodedSeasonRef],
  );

  const selectedSeason = useMemo(
    () =>
      seasons.find((season) => season.name === selectedSeasonName) ??
      selectedSeasonOverride,
    [seasons, selectedSeasonName, selectedSeasonOverride],
  );

  useEffect(() => {
    if (
      !selectedSeasonName ||
      seasons.some((season) => season.name === selectedSeasonName)
    ) {
      setSelectedSeasonOverride(null);
      return;
    }

    let cancelled = false;
    repo
      .getSeason(selectedSeasonName)
      .then((season: SeasonDetail) => {
        if (!cancelled) {
          setSelectedSeasonOverride(season);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedSeasonOverride(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [repo, seasons, selectedSeasonName]);

  const freeplaySeasons = useMemo(
    () =>
      seasons.filter(
        (season) =>
          seasonTabModeForTournamentType(season.tournament_type) === "freeplay",
      ),
    [seasons],
  );

  const tournamentSeasons = useMemo(
    () =>
      seasons.filter(
        (season) =>
          seasonTabModeForTournamentType(season.tournament_type) ===
          "tournament",
      ),
    [seasons],
  );

  const selectedMode: SeasonTabMode = useMemo(() => {
    if (pathname.startsWith("/observatory/freeplay")) {
      return "freeplay";
    }
    if (pathname.startsWith("/observatory/tournament")) {
      return "tournament";
    }
    if (selectedSeason) {
      return seasonTabModeForTournamentType(selectedSeason.tournament_type);
    }
    if (freeplaySeasons.length > 0) {
      return "freeplay";
    }
    return "tournament";
  }, [freeplaySeasons.length, pathname, selectedSeason]);

  const tabSeasons =
    selectedMode === "freeplay" ? freeplaySeasons : tournamentSeasons;

  const seasonOptions: SeasonOption[] = useMemo(() => {
    const formatLabel = (season: SeasonSummary) => {
      const parts = [season.display_name];
      if (!season.public) parts.push("(private)");
      return parts.join(" ");
    };
    const options = tabSeasons.map((season) => ({
      value: season.name,
      label: formatLabel(season),
    }));
    if (
      selectedSeasonName &&
      selectedSeason &&
      !options.some((option) => option.value === selectedSeasonName)
    ) {
      options.unshift({
        value: selectedSeasonName,
        label: formatLabel(selectedSeason),
      });
    }
    return options;
  }, [selectedSeason, selectedSeasonName, tabSeasons]);
  const [versions, setVersions] = useState<SeasonVersionInfo[]>([]);
  const [isLoadingVersions, setIsLoadingVersions] = useState(false);
  const [versionsRefreshNonce, setVersionsRefreshNonce] = useState(0);
  const router = useRouter();

  useEffect(() => {
    let cancelled = false;
    setIsLoadingCompatVersions(true);
    setCompatVersionError(null);
    repo
      .getAvailableCompatVersions()
      .then((versions) => {
        if (cancelled) {
          return;
        }
        const options = versions.map((version) => ({
          value: version,
          label: version,
        }));
        setCompatVersionOptions(options);
        setRollCompatVersion((current) => {
          if (options.length === 0) {
            return "";
          }
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
        setUpdateCompatVersion((current) => {
          if (options.length === 0) {
            return "";
          }
          return options.some((option) => option.value === current)
            ? current
            : options[0].value;
        });
      })
      .catch((error: unknown) => {
        if (cancelled) {
          return;
        }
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
    let cancelled = false;
    if (!selectedSeasonName) {
      setVersions([]);
      return;
    }
    setVersions([]);
    setIsLoadingVersions(true);
    repo
      .getSeasonVersions(selectedSeasonName)
      .then((data) => {
        if (!cancelled) {
          setVersions(data);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setVersions([]);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingVersions(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [repo, selectedSeasonName, versionsRefreshNonce]);

  useEffect(() => {
    if (isSoftmaxTeamMember || isSoftmaxAdmin) {
      return;
    }
    setIsInternalActionsOpen(false);
  }, [isSoftmaxAdmin, isSoftmaxTeamMember]);

  const versionOptions: VersionOption[] = useMemo(
    () =>
      versions
        .slice()
        .sort((a, b) => b.version - a.version)
        .map((v) => ({
          value: v.version,
          canonical: v.canonical,
          label: formatSeasonVersionLabel(v),
        })),
    [versions],
  );

  const selectedVersion = useMemo(() => {
    if (!selectedSeasonName || versionOptions.length === 0) {
      return null;
    }
    if (selectedSeasonVersion) {
      return (
        versionOptions.find(
          (option) => option.value === selectedSeasonVersion,
        ) ?? null
      );
    }
    return (
      versionOptions.find((option) => option.canonical) ?? versionOptions[0]
    );
  }, [selectedSeasonName, selectedSeasonVersion, versionOptions]);

  const handleSeasonChange = (option: SeasonOption | null) => {
    if (option) {
      router.push(seasonRoute(option.value, { mode: selectedMode }));
    }
  };

  const handleVersionChange = (option: VersionOption | null) => {
    if (!selectedSeasonName) {
      return;
    }
    if (!option) {
      router.push(seasonRoute(selectedSeasonName, { mode: selectedMode }));
      return;
    }
    router.push(
      seasonRoute(
        formatSeasonRef(selectedSeasonName, option.value, option.canonical),
        { mode: selectedMode },
      ),
    );
  };

  const nextVersion = useMemo(() => {
    if (versions.length === 0) {
      return null;
    }
    return Math.max(...versions.map((version) => version.version)) + 1;
  }, [versions]);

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

  const isRollingBusy =
    isRolling || isLoadingVersions || isLoadingCompatVersions;
  const isUpdatingCompatBusy =
    isUpdatingCurrentCompat || isLoadingCompatVersions;
  const currentCompatVersionLabel = selectedSeason?.compat_version ?? "none";
  const canOpenInternalActions =
    !!selectedSeasonName &&
    !!selectedSeason?.id &&
    (isSoftmaxTeamMember || isSoftmaxAdmin);

  const rollDescription = useMemo(() => {
    if (selectedMode === "freeplay") {
      return "Creates a fresh season with empty pools. No players are migrated. The new season keeps the current public and hidden settings.";
    }
    return "Creates a new season and migrates all active entry pool submissions forward. The new season keeps the current public and hidden settings.";
  }, [selectedMode]);

  const triggerRef = useRef<HTMLSpanElement>(null);

  const closeInternalActions = () => {
    if (isRolling || isUpdatingCurrentCompat) {
      return;
    }
    setIsInternalActionsOpen(false);
  };

  const { context } = useFloating({
    open: isInternalActionsOpen,
    onOpenChange: (open) => {
      if (!open) {
        closeInternalActions();
      }
    },
  });

  const dismiss = useDismiss(context);
  const role = useRole(context, { role: "dialog" });
  const { getFloatingProps } = useInteractions([dismiss, role]);

  const openInternalActions = () => {
    setRollError(null);
    setUpdateCompatError(null);
    setIsInternalActionsOpen(true);
  };

  const handleRollSeason = async () => {
    if (
      !isSoftmaxTeamMember ||
      !selectedSeasonName ||
      !selectedSeason?.id ||
      nextVersion === null
    ) {
      return;
    }
    const compatVersion = rollCompatVersion.trim();
    if (!compatVersion) {
      setRollError("Compat version is required");
      return;
    }
    setIsRolling(true);
    setRollError(null);
    try {
      const newSeason = await repo.rollSeason(selectedSeason.id, compatVersion);
      setRollCompatVersion(compatVersion);
      setIsInternalActionsOpen(false);
      setVersionsRefreshNonce((current) => current + 1);
      router.push(
        seasonRoute(newSeason.name, {
          mode: seasonTabModeForTournamentType(newSeason.tournament_type),
        }),
      );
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
    if (!isSoftmaxTeamMember || !selectedSeason?.id) {
      return;
    }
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
      setUpdateCompatVersion(compatVersion);
      setIsInternalActionsOpen(false);
      setVersionsRefreshNonce((current) => current + 1);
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
    <div className="space-y-3">
      {compatVersionError && (
        <div className="text-sm text-red-500">{compatVersionError}</div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Select
          options={seasonOptions}
          value={
            seasonOptions.find(
              (option) => option.value === selectedSeasonName,
            ) ?? null
          }
          onChange={handleSeasonChange}
          size="lg"
          isSearchable={false}
          placeholder={`Select ${selectedMode === "freeplay" ? "freeplay" : "tournament"} season...`}
          instanceId="season-select"
        />
        <Select
          options={versionOptions}
          value={selectedVersion}
          onChange={handleVersionChange}
          size="lg"
          isSearchable={false}
          placeholder={
            selectedSeasonName ? "Select version..." : "Select season first"
          }
          instanceId="season-version-select"
          isDisabled={!selectedSeasonName || isLoadingVersions}
        />
        {canOpenInternalActions && (
          <span ref={triggerRef}>
            <Button onClick={openInternalActions} size="sm">
              Internal Actions
            </Button>
          </span>
        )}
      </div>
      {canOpenInternalActions && isInternalActionsOpen && (
        <FloatingFocusManager context={context} returnFocus={triggerRef}>
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
            onClick={closeInternalActions}
          >
            <div
              aria-labelledby="season-internal-actions-title"
              className="bg-surface border-border w-full max-w-xl space-y-4 rounded-lg border p-6 shadow-xl"
              onClick={(e) => e.stopPropagation()}
              {...getFloatingProps()}
            >
              <div className="space-y-1">
                <h2
                  id="season-internal-actions-title"
                  className="text-base font-semibold"
                >
                  Internal Actions
                </h2>
                <p className="text-foreground-muted text-sm">
                  {selectedSeason?.display_name ?? selectedSeasonName}
                </p>
              </div>

              {isSoftmaxAdmin && selectedSeason && (
                <SeasonAdminBox season={selectedSeason} />
              )}

              {isSoftmaxTeamMember && (
                <>
                  <div className="border-border bg-background space-y-4 rounded-lg border p-4">
                    <div className="space-y-1">
                      <div className="text-foreground text-sm font-medium">
                        Update current season compat version
                      </div>
                      <p className="text-foreground-muted text-sm">
                        Current compat version:{" "}
                        <span className="font-mono">
                          {currentCompatVersionLabel}
                        </span>
                      </p>
                    </div>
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
                        instanceId="season-update-compat-version-dialog-select"
                        isDisabled={
                          isUpdatingCompatBusy ||
                          compatVersionOptions.length === 0
                        }
                      />
                    </div>
                    {updateCompatError && (
                      <p className="text-xs text-red-600">
                        {updateCompatError}
                      </p>
                    )}
                    <div className="flex justify-end">
                      <Button
                        onClick={handleUpdateCurrentCompatVersion}
                        theme="primary"
                        disabled={
                          isUpdatingCompatBusy ||
                          !updateCompatVersion.trim() ||
                          compatVersionOptions.length === 0
                        }
                      >
                        {isUpdatingCurrentCompat
                          ? "Updating..."
                          : "Update compat"}
                      </Button>
                    </div>
                  </div>

                  <div className="border-border bg-background space-y-4 rounded-lg border p-4">
                    <div className="space-y-1">
                      <div className="text-foreground text-sm font-medium">
                        {nextVersion === null
                          ? "Make new season"
                          : `Make new season (v${nextVersion})`}
                      </div>
                      <p className="text-foreground-muted text-xs">
                        {rollDescription}
                      </p>
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                        Compat version
                      </label>
                      <Select
                        options={compatVersionOptions}
                        value={selectedRollCompatVersion}
                        onChange={(option) =>
                          setRollCompatVersion(option?.value ?? "")
                        }
                        size="sm"
                        isSearchable={false}
                        placeholder={
                          isLoadingCompatVersions
                            ? "Loading compat versions..."
                            : "Select compat version..."
                        }
                        instanceId="season-roll-compat-version-dialog-select"
                        isDisabled={
                          isRollingBusy || compatVersionOptions.length === 0
                        }
                      />
                    </div>
                    {rollError && (
                      <p className="text-xs text-red-600">{rollError}</p>
                    )}
                    <div className="flex justify-end">
                      <Button
                        onClick={handleRollSeason}
                        theme="primary"
                        disabled={
                          isRollingBusy ||
                          !rollCompatVersion.trim() ||
                          compatVersionOptions.length === 0 ||
                          nextVersion === null
                        }
                      >
                        {isRolling ? "Creating..." : "Make new season"}
                      </Button>
                    </div>
                  </div>
                </>
              )}

              <div className="flex justify-end">
                <Button
                  onClick={closeInternalActions}
                  theme="tertiary"
                  disabled={isRolling || isUpdatingCurrentCompat}
                >
                  Close
                </Button>
              </div>
            </div>
          </div>
        </FloatingFocusManager>
      )}
    </div>
  );
};
