"use client";

import { useRouter } from "next/navigation";
import { FC, use, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { Select } from "@observatory/components/Select";
import { getDisplayMessage } from "@observatory/lib/error-classification";
import { policyExperimentalRoute } from "@observatory/lib/routes";

type SeasonOption = {
  value: string;
  label: string;
};

export const SubmitPolicyToSeasonForm: FC<{
  policyId: string;
  policyVersionId: string;
  seasons: SeasonOption[];
  excludedSeasonNames?: string[];
  buttonLabel?: string;
  redirectHref?: string;
}> = ({
  policyId,
  policyVersionId,
  seasons,
  excludedSeasonNames = [],
  buttonLabel = "Submit to a Different Season",
  redirectHref,
}) => {
  const router = useRouter();
  const { repo } = use(AppContext);
  const availableSeasons = useMemo(
    () =>
      seasons.filter((season) => !excludedSeasonNames.includes(season.value)),
    [excludedSeasonNames, seasons],
  );
  const [isOpen, setIsOpen] = useState(false);
  const [selectedSeason, setSelectedSeason] = useState<SeasonOption | null>(
    availableSeasons[0] ?? null,
  );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  if (availableSeasons.length === 0) {
    return null;
  }

  return (
    <>
      <Button
        theme="secondary"
        onClick={() => {
          setSelectedSeason(availableSeasons[0] ?? null);
          setErrorMessage(null);
          setIsOpen(true);
        }}
      >
        {buttonLabel}
      </Button>

      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <div className="space-y-1">
              <h2 className="text-foreground text-base font-semibold">
                Submit to a Season
              </h2>
              <p className="text-foreground-muted text-sm">
                Choose a season for this policy version.
              </p>
            </div>

            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
                Season
              </label>
              <Select<SeasonOption>
                instanceId="submit-policy-season"
                value={selectedSeason}
                onChange={setSelectedSeason}
                options={availableSeasons}
                isSearchable={false}
              />
            </div>

            {errorMessage && (
              <div className="text-sm text-red-600">{errorMessage}</div>
            )}

            <div className="flex justify-end gap-2">
              <Button
                theme="tertiary"
                disabled={isSubmitting}
                onClick={() => {
                  setIsOpen(false);
                  setErrorMessage(null);
                }}
              >
                Cancel
              </Button>
              <Button
                theme="primary"
                disabled={!selectedSeason || isSubmitting}
                onClick={async () => {
                  if (!selectedSeason) return;
                  setIsSubmitting(true);
                  setErrorMessage(null);
                  try {
                    await repo.submitToSeason(
                      selectedSeason.value,
                      policyVersionId,
                    );
                    const href =
                      redirectHref ??
                      `${policyExperimentalRoute(policyId)}?versionId=${encodeURIComponent(policyVersionId)}&season=${encodeURIComponent(selectedSeason.value)}`;
                    router.push(href);
                    router.refresh();
                    setIsOpen(false);
                  } catch (error) {
                    setErrorMessage(
                      error instanceof Error
                        ? getDisplayMessage(error)
                        : "Failed to submit policy",
                    );
                  } finally {
                    setIsSubmitting(false);
                  }
                }}
              >
                {isSubmitting ? "Submitting..." : "Confirm Submission"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
