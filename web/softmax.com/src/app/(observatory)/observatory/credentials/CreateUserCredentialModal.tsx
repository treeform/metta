"use client";
import { useRouter } from "next/navigation";
import { FC, use, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { Input } from "@observatory/components/Input";
import { Spinner } from "@observatory/components/Spinner";
import type { CredentialCreateResponse } from "@observatory/lib/api";
import { getDisplayMessage } from "@observatory/lib/error-classification";

type ModalState =
  | { type: "closed" }
  | { type: "form" }
  | { type: "submitting" }
  | { type: "success"; result: CredentialCreateResponse }
  | { type: "error"; error: string };

export const CreateUserCredentialModal: FC = () => {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [modal, setModal] = useState<ModalState>({ type: "closed" });
  const [name, setName] = useState("");
  const [allowWriteAccess, setAllowWriteAccess] = useState(true);

  const open = () => {
    setName("");
    setAllowWriteAccess(true);
    setModal({ type: "form" });
  };

  const close = () => {
    setModal({ type: "closed" });
    router.refresh();
  };

  const submit = async () => {
    if (!name.trim()) return;
    setModal({ type: "submitting" });
    try {
      const result = await repo.createUserCredential(
        name.trim(),
        allowWriteAccess ? ["write"] : [],
      );
      setModal({ type: "success", result });
    } catch (err: unknown) {
      setModal({
        type: "error",
        error:
          err instanceof Error
            ? getDisplayMessage(err)
            : "Failed to create credential",
      });
    }
  };

  return (
    <>
      <Button
        onClick={open}
        theme="primary"
        size="md"
        disabled={modal.type !== "closed"}
      >
        + Create
      </Button>

      {modal.type !== "closed" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-surface border-border w-full max-w-lg space-y-4 rounded-lg border p-6 shadow-xl">
            {modal.type === "success" ? (
              <>
                <h2 className="text-base font-semibold">
                  User Credential Created
                </h2>
                <p className="text-sm font-medium text-amber-600 dark:text-amber-400">
                  Copy your token now — it won&apos;t be shown again.
                </p>
                <div className="space-y-1.5">
                  <p className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                    Token
                  </p>
                  <CopyableUri
                    uri={modal.result.token}
                    label="Copy token"
                    width="full"
                  />
                </div>
                <div className="flex justify-end">
                  <Button onClick={close} theme="primary">
                    Done
                  </Button>
                </div>
              </>
            ) : (
              <>
                <h2 className="text-base font-semibold">
                  Create User Credential
                </h2>
                <div className="space-y-1.5">
                  <label className="text-foreground-muted text-xs font-bold tracking-[0.04em] uppercase">
                    Name
                  </label>
                  <Input
                    value={name}
                    onChange={setName}
                    placeholder="my-credential"
                  />
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={allowWriteAccess}
                    onChange={(e) => setAllowWriteAccess(e.target.checked)}
                    disabled={modal.type === "submitting"}
                  />
                  Allow write access
                </label>
                {modal.type === "error" && (
                  <p className="text-xs text-red-600">{modal.error}</p>
                )}
                <div className="flex justify-end gap-2">
                  <Button
                    onClick={() => setModal({ type: "closed" })}
                    theme="tertiary"
                    disabled={modal.type === "submitting"}
                  >
                    Cancel
                  </Button>
                  <Button
                    onClick={submit}
                    theme="primary"
                    disabled={modal.type === "submitting" || !name.trim()}
                  >
                    {modal.type === "submitting" ? (
                      <span className="flex items-center gap-2">
                        <Spinner size="sm" />
                        Creating...
                      </span>
                    ) : (
                      "Create"
                    )}
                  </Button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
};
