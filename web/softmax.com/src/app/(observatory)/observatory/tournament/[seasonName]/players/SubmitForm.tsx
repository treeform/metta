"use client";
import { useRouter } from "next/navigation";
import { FC, use, useEffect, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { PolicyVersionPickerModal } from "@observatory/components/PolicyVersionPickerModal";
import type { PolicyVersionRow } from "@observatory/lib/api";
import { getDisplayMessage } from "@observatory/lib/error-classification";

export const SubmitForm: FC<{
  seasonName: string;
  existingPolicyVersionIds: Set<string>;
}> = ({ seasonName, existingPolicyVersionIds }) => {
  const { repo } = use(AppContext);
  const [selectedVersion, setSelectedVersion] =
    useState<PolicyVersionRow | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);
  const [locallySubmittedVersionIds, setLocallySubmittedVersionIds] = useState<
    Set<string>
  >(new Set());

  const seasonVersionMatch = seasonName.match(/^(.*?)(?::v|:)(\d+)$/);
  const seasonVersion = seasonVersionMatch
    ? Number(seasonVersionMatch[2])
    : null;
  const isVersionedSeason =
    seasonVersion !== null && Number.isFinite(seasonVersion);

  const router = useRouter();
  const submittedVersionIds = useMemo(() => {
    const merged = new Set(existingPolicyVersionIds);
    for (const id of locallySubmittedVersionIds) {
      merged.add(id);
    }
    return merged;
  }, [existingPolicyVersionIds, locallySubmittedVersionIds]);

  useEffect(() => {
    if (!submitSuccess && !submitError) return;
    const timer = setTimeout(() => {
      setSubmitSuccess(null);
      setSubmitError(null);
    }, 10000);
    return () => clearTimeout(timer);
  }, [submitSuccess, submitError]);

  const handleSubmit = async () => {
    if (isVersionedSeason) {
      setSubmitError("Submissions are only allowed on the current season.");
      return;
    }
    if (!selectedVersion) return;
    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);
    try {
      const submittedVersionId = selectedVersion.id;
      const result = await repo.submitToSeason(seasonName, submittedVersionId);
      setSubmitSuccess(`Submitted to pools: ${result.pools.join(", ")}`);
      setLocallySubmittedVersionIds((prev) => {
        const next = new Set(prev);
        next.add(submittedVersionId);
        return next;
      });
      setSelectedVersion(null);
      router.refresh();
    } catch (err: unknown) {
      setSubmitError(
        err instanceof Error ? getDisplayMessage(err) : "Unknown error",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const isAlreadySubmitted =
    selectedVersion && submittedVersionIds.has(selectedVersion.id);

  return (
    <div>
      <div className="text-foreground-muted mb-2 text-xs">
        Submit new player
      </div>
      <div className="flex items-end gap-3">
        <div className="flex-1">
          <PolicyVersionPickerModal
            instanceId="policy-select"
            value={selectedVersion}
            onChange={setSelectedVersion}
          />
        </div>

        <Button
          onClick={handleSubmit}
          theme="primary"
          disabled={
            !selectedVersion ||
            submitting ||
            !!isAlreadySubmitted ||
            isVersionedSeason
          }
        >
          {submitting ? "..." : "Submit"}
        </Button>
      </div>

      {isVersionedSeason && (
        <div className="mt-1 text-xs text-amber-600">
          Submissions are only allowed on the current season.
        </div>
      )}
      {isAlreadySubmitted && (
        <div className="mt-1 text-xs text-amber-600">Already in season</div>
      )}
      {submitError && (
        <div className="mt-1 text-xs text-red-600">{submitError}</div>
      )}
      {submitSuccess && (
        <div className="mt-1 text-xs text-green-600">{submitSuccess}</div>
      )}
    </div>
  );
};
