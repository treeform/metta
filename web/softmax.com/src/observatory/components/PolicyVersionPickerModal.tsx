"use client";

import clsx from "clsx";
import { FC, use, useEffect, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import type { PolicyVersionRow } from "@observatory/lib/api";
import { getDisplayMessage } from "@observatory/lib/error-classification";

import { Button } from "./Button";
import { Spinner } from "./Spinner";

const SEARCH_LIMIT = 20;
const SEARCH_DEBOUNCE_MS = 200;

function formatPolicyVersionLabel(
  policyVersion: Pick<PolicyVersionRow, "name" | "version">,
): string {
  return `${policyVersion.name}:v${policyVersion.version}`;
}

export const PolicyVersionPickerModal: FC<{
  instanceId: string;
  value: PolicyVersionRow | null;
  onChange: (value: PolicyVersionRow | null) => void;
  placeholder?: string;
}> = ({ instanceId, value, onChange, placeholder = "Search policies..." }) => {
  const { repo } = use(AppContext);
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PolicyVersionRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    setIsOpen(false);
    setQuery("");
    setError(null);
  };

  useEffect(() => {
    if (!isOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;

    let ignore = false;
    setLoading(true);
    setError(null);

    const timeoutId = setTimeout(() => {
      repo
        .searchPolicyVersions({
          q: query,
          limit: SEARCH_LIMIT,
        })
        .then((response) => {
          if (ignore) return;
          setResults(response.entries);
        })
        .catch((err: unknown) => {
          if (ignore) return;
          setError(
            err instanceof Error
              ? getDisplayMessage(err)
              : "Failed to load policies",
          );
        })
        .finally(() => {
          if (ignore) return;
          setLoading(false);
        });
    }, SEARCH_DEBOUNCE_MS);

    return () => {
      ignore = true;
      clearTimeout(timeoutId);
    };
  }, [isOpen, query, repo]);

  return (
    <>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          className={clsx(
            "border-border-strong bg-surface text-foreground flex min-h-8 w-full items-center justify-between rounded-md border px-3 py-1.5 text-left text-sm",
            "focus:border-[var(--accent)] focus:ring-2 focus:ring-[var(--accent-soft)] focus:outline-none",
          )}
        >
          <span className={clsx("truncate", !value && "text-foreground-muted")}>
            {value ? formatPolicyVersionLabel(value) : placeholder}
          </span>
          <span className="text-foreground-muted ml-3 text-xs">
            {value ? "Change" : "Browse"}
          </span>
        </button>
        {value && (
          <Button onClick={() => onChange(null)} theme="tertiary" size="sm">
            Clear
          </Button>
        )}
      </div>

      {isOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              close();
            }
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={`${instanceId}-title`}
            className="bg-surface border-border flex max-h-[min(80vh,48rem)] w-full max-w-2xl flex-col overflow-hidden rounded-lg border shadow-xl"
          >
            <div className="border-border flex items-start justify-between gap-4 border-b px-4 py-4">
              <div>
                <h2
                  id={`${instanceId}-title`}
                  className="text-base font-semibold"
                >
                  Select Policy Version
                </h2>
                <p className="text-foreground-muted mt-1 text-xs">
                  Search by policy name, or use <code>policy:v12</code> to jump
                  to an exact version.
                </p>
              </div>
              <Button onClick={close} theme="tertiary" size="sm">
                Close
              </Button>
            </div>

            <div className="border-border border-b px-4 py-3">
              <input
                autoFocus
                type="text"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={placeholder}
                className={clsx(
                  "border-border-strong bg-surface text-foreground box-border w-full rounded-md border px-3 py-2 text-sm",
                  "focus:border-[var(--accent)] focus:ring-2 focus:ring-[var(--accent-soft)] focus:outline-none",
                )}
              />
            </div>

            <div className="min-h-40 flex-1 overflow-y-auto">
              {loading ? (
                <div className="text-foreground-muted flex items-center gap-2 px-4 py-6 text-sm">
                  <Spinner size="sm" />
                  Loading policy versions...
                </div>
              ) : error ? (
                <div className="px-4 py-6 text-sm text-red-600">{error}</div>
              ) : results.length === 0 ? (
                <div className="text-foreground-muted px-4 py-6 text-sm">
                  No policy versions found.
                </div>
              ) : (
                <div className="divide-border divide-y">
                  {results.map((result) => {
                    const isSelected = result.id === value?.id;
                    return (
                      <button
                        key={result.id}
                        type="button"
                        className={clsx(
                          "hover:bg-surface-alt w-full px-4 py-3 text-left",
                          isSelected && "bg-[var(--accent-soft)]/40",
                        )}
                        onClick={() => {
                          onChange(result);
                          close();
                        }}
                      >
                        <div className="text-sm font-medium">
                          {formatPolicyVersionLabel(result)}
                        </div>
                        <div className="text-foreground-muted mt-1 text-xs">
                          {isSelected
                            ? "Currently selected"
                            : "Select this version"}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
};
