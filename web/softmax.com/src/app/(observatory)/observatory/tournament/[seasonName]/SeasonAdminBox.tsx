"use client";

import { FC, use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { getDisplayMessage } from "@observatory/lib/error-classification";
import type { SeasonDetail } from "@observatory/lib/api";

type Props = {
  season: Pick<SeasonDetail, "id" | "canonical" | "public">;
};

type SeasonVisibility = {
  public: boolean;
  hidden: boolean;
};

export const SeasonAdminBox: FC<Props> = ({ season }) => {
  const { repo, isSoftmaxAdmin } = use(AppContext);
  const router = useRouter();
  const [currentVisibility, setCurrentVisibility] =
    useState<SeasonVisibility | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [publicValue, setPublicValue] = useState(season.public);
  const [hiddenValue, setHiddenValue] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPublicValue(season.public);
  }, [season.id, season.public]);

  useEffect(() => {
    if (!isSoftmaxAdmin) {
      return;
    }
    if (!season.canonical) {
      setCurrentVisibility(null);
      setHiddenValue(false);
      setIsLoading(false);
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setError(null);

    repo
      .getCurrentSeasonVisibility(season.id)
      .then((visibility) => {
        if (cancelled) {
          return;
        }
        setCurrentVisibility(visibility);
        setPublicValue(visibility.public);
        setHiddenValue(visibility.hidden);
      })
      .catch((err: unknown) => {
        if (cancelled) {
          return;
        }
        setError(
          err instanceof Error
            ? getDisplayMessage(err)
            : "Failed to load season visibility",
        );
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [isSoftmaxAdmin, repo, season.canonical, season.id]);

  if (!isSoftmaxAdmin) {
    return null;
  }

  const hasChanges =
    currentVisibility !== null &&
    (currentVisibility.public !== publicValue ||
      currentVisibility.hidden !== hiddenValue);

  const handleReset = () => {
    if (!currentVisibility) {
      return;
    }
    setPublicValue(currentVisibility.public);
    setHiddenValue(currentVisibility.hidden);
    setError(null);
  };

  const handleSave = async () => {
    if (!season.canonical) {
      return;
    }
    setIsSaving(true);
    setError(null);
    try {
      const updated = await repo.updateCurrentSeasonVisibility(season.id, {
        public: publicValue,
        hidden: hiddenValue,
      });
      setCurrentVisibility(updated);
      setPublicValue(updated.public);
      setHiddenValue(updated.hidden);
      router.refresh();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? getDisplayMessage(err)
          : "Failed to update season visibility",
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="border-border bg-surface rounded-xl border p-4 shadow-sm">
      <div className="space-y-1">
        <div className="text-foreground-muted text-[11px] font-semibold tracking-[0.12em] uppercase">
          Visibility
        </div>
        <div className="text-foreground-muted text-sm">
          Update season visibility here. Hidden only removes the season from
          list endpoints and selectors; direct season routes still work.
        </div>
      </div>

      {!season.canonical ? (
        <div className="text-foreground-muted mt-3 text-sm">
          Visibility can only be edited on the current canonical season.
        </div>
      ) : isLoading ? (
        <div className="text-foreground-muted mt-3 text-sm">
          Loading visibility...
        </div>
      ) : (
        <div className="mt-3 space-y-3">
          <label className="border-border bg-background flex gap-3 rounded-lg border p-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded accent-[var(--accent)]"
              checked={publicValue}
              disabled={isSaving}
              onChange={(event) => setPublicValue(event.target.checked)}
            />
            <div>
              <div className="text-foreground text-sm font-medium">Public</div>
              <div className="text-foreground-muted mt-0.5 text-xs">
                Non-Softmax users can open this season directly.
              </div>
            </div>
          </label>

          <label className="border-border bg-background flex gap-3 rounded-lg border p-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded accent-[var(--accent)]"
              checked={hiddenValue}
              disabled={isSaving}
              onChange={(event) => setHiddenValue(event.target.checked)}
            />
            <div>
              <div className="text-foreground text-sm font-medium">Hidden</div>
              <div className="text-foreground-muted mt-0.5 text-xs">
                Remove this season from season list endpoints and selectors.
              </div>
            </div>
          </label>

          {error && <div className="text-sm text-red-600">{error}</div>}

          <div className="flex justify-end gap-2">
            <Button
              onClick={handleReset}
              theme="tertiary"
              size="sm"
              disabled={!hasChanges || isSaving}
            >
              Reset
            </Button>
            <Button
              onClick={handleSave}
              size="sm"
              disabled={!hasChanges || isSaving}
            >
              {isSaving ? "Saving..." : "Save visibility"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
