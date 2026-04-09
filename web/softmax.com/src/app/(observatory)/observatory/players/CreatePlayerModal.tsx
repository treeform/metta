"use client";
import { useRouter } from "next/navigation";
import { use, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { Input } from "@observatory/components/Input";
import { Spinner } from "@observatory/components/Spinner";
import { getDisplayMessage } from "@observatory/lib/error-classification";

type ModalState = "closed" | "form" | "submitting" | "error";

export const CreatePlayerModal = () => {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [modal, setModal] = useState<ModalState>("closed");
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const open = () => {
    setName("");
    setError("");
    setModal("form");
  };

  const close = () => {
    setModal("closed");
    router.refresh();
  };

  const submit = async () => {
    if (!name.trim()) return;
    setModal("submitting");
    try {
      await repo.createPlayer(name.trim());
      close();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? getDisplayMessage(err)
          : "Failed to create player",
      );
      setModal("error");
    }
  };

  return (
    <>
      <Button
        onClick={open}
        theme="primary"
        size="md"
        disabled={modal !== "closed"}
      >
        + Create
      </Button>

      {modal !== "closed" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            <h2 className="text-base font-semibold">Create Player</h2>
            <div className="space-y-1.5">
              <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                Name
              </label>
              <Input value={name} onChange={setName} placeholder="my-player" />
            </div>
            {modal === "error" && (
              <p className="text-xs text-red-600">{error}</p>
            )}
            <div className="flex justify-end gap-2">
              <Button
                onClick={() => setModal("closed")}
                theme="tertiary"
                disabled={modal === "submitting"}
              >
                Cancel
              </Button>
              <Button
                onClick={submit}
                theme="primary"
                disabled={modal === "submitting" || !name.trim()}
              >
                {modal === "submitting" ? (
                  <span className="flex items-center gap-2">
                    <Spinner size="sm" />
                    Creating...
                  </span>
                ) : (
                  "Create"
                )}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
