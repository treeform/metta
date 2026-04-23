"use client";

import { useRouter } from "next/navigation";
import { FC, use, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { getDisplayMessage } from "@observatory/lib/error-classification";

export const CancelAssayRunButton: FC<{ runId: string }> = ({ runId }) => {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCancel = async () => {
    setCancelling(true);
    setError(null);
    try {
      await repo.cancelAssayRun(runId);
      router.refresh();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? getDisplayMessage(err)
          : "Failed to cancel assay run",
      );
    } finally {
      setCancelling(false);
    }
  };

  return (
    <div className="flex items-center gap-3">
      <Button
        onClick={handleCancel}
        theme="secondary"
        size="sm"
        disabled={cancelling}
      >
        {cancelling ? "Cancelling..." : "Cancel Run"}
      </Button>
      {error && <span className="text-xs text-red-600">{error}</span>}
    </div>
  );
};
