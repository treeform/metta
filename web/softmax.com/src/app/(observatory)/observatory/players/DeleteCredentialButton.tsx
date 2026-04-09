"use client";
import { useRouter } from "next/navigation";
import { use, useState } from "react";
import { toast } from "react-toastify";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { Spinner } from "@observatory/components/Spinner";

export const DeleteCredentialButton = ({
  playerId,
  id,
  name,
}: {
  playerId: string;
  id: string;
  name: string;
}) => {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await repo.deletePlayerCredential(playerId, id);
      router.refresh();
    } catch (err: unknown) {
      toast.error(`Failed to delete credential ${name}.`, {
        autoClose: 3000,
        hideProgressBar: true,
        toastId: `delete-credential-error-${id}`,
      });
      setDeleting(false);
      setConfirming(false);
    }
  };

  if (!confirming) {
    return (
      <Button onClick={() => setConfirming(true)} theme="tertiary">
        Revoke
      </Button>
    );
  }

  return (
    <div className="flex items-center gap-1">
      <Button onClick={handleDelete} theme="tertiary" disabled={deleting}>
        <div className="text-red-600">
          {deleting ? <Spinner size="sm" /> : "Confirm"}
        </div>
      </Button>
      <Button
        onClick={() => setConfirming(false)}
        theme="tertiary"
        disabled={deleting}
      >
        Cancel
      </Button>
    </div>
  );
};
