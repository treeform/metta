"use client";

import { useRouter } from "next/navigation";
import { FC, use, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { getDisplayMessage } from "@observatory/lib/error-classification";

export const RequestAssayRunButton: FC<{
  policyVersionId: string;
  hasPendingRun: boolean;
}> = ({ policyVersionId, hasPendingRun }) => {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await repo.submitAssayRun(policyVersionId);
      router.refresh();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? getDisplayMessage(err)
          : "Failed to submit assay run",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex items-center gap-3">
      <Button
        onClick={handleSubmit}
        theme="secondary"
        size="sm"
        disabled={submitting || hasPendingRun}
      >
        {submitting ? "Submitting..." : "Request Assay Run"}
      </Button>
      {hasPendingRun && (
        <span className="text-foreground-muted text-xs">
          A run is already in progress.
        </span>
      )}
      {error && <span className="text-xs text-red-600">{error}</span>}
    </div>
  );
};
