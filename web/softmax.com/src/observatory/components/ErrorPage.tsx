"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Button } from "@/components/Button";
import {
  useRegisterErrorReset,
  useResetError,
} from "@observatory/components/ResetErrorContext";
import {
  getServerSnapshot as getOutageServerSnapshot,
  getSnapshot as getOutageSnapshot,
  setOutageSimulated,
  subscribe as subscribeOutage,
} from "@observatory/lib/debug/simulate-outage";
import {
  getDisplayMessage,
  isTransient,
  maxRetries,
  retryDelayMs,
} from "@observatory/lib/error-classification";

// Persists retry counts across component remounts (which happen on each reset()).
// Keyed by errorKey so switching to a new error resets the budget.
const retryRegistry = new Map<string, number>();

/** Clear the retry registry — for use in tests only. */
export function _resetRetryRegistry() {
  retryRegistry.clear();
}

export function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useRegisterErrorReset(reset);
  const resetError = useResetError();
  const outageActive = useSyncExternalStore(
    subscribeOutage,
    getOutageSnapshot,
    getOutageServerSnapshot,
  );

  const maxAutoRetries = maxRetries(error);
  // Stable key for this error — persists retry count across remounts.
  const errorKey = `${maxAutoRetries}:${error.message}`;
  if (!retryRegistry.has(errorKey)) {
    retryRegistry.set(errorKey, 0);
  }
  const retryCount = useRef(retryRegistry.get(errorKey)!);
  retryCount.current = retryRegistry.get(errorKey)!;

  const [autoRetrying, setAutoRetrying] = useState(
    () => retryCount.current < maxAutoRetries,
  );

  useEffect(() => {
    setAutoRetrying(retryCount.current < maxAutoRetries);
    if (retryCount.current >= maxAutoRetries) {
      console.error(error);
      return;
    }
    retryCount.current++;
    retryRegistry.set(errorKey, retryCount.current);
    const timer = setTimeout(() => {
      (resetError ?? reset)();
    }, retryDelayMs(retryCount.current));
    return () => clearTimeout(timer);
  }, [error, reset, resetError, maxAutoRetries, errorKey]);

  if (autoRetrying) {
    return (
      <div className="text-foreground-muted flex h-64 items-center justify-center gap-3">
        <div className="h-5 w-5 animate-spin rounded-full border-2 border-current border-t-transparent" />
        <span className="text-sm">Retrying...</span>
      </div>
    );
  }

  const transient = isTransient(error);
  const displayMessage = getDisplayMessage(error);

  if (transient) {
    return (
      <div className="flex min-h-96 items-center justify-center p-8">
        <div className="border-accent/20 bg-surface dark:border-accent/40 w-full max-w-md rounded-2xl border p-8 shadow-lg">
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="bg-accent-soft mb-4 flex h-14 w-14 items-center justify-center rounded-full">
              <svg
                className="text-accent-strong h-7 w-7"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={1.5}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z"
                />
              </svg>
            </div>
            <h2 className="text-foreground mb-2 text-xl font-semibold">
              Observatory is temporarily unavailable
            </h2>
            <p className="text-foreground-muted text-sm">
              {displayMessage}. Please try again in a moment.
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <Button onClick={() => (resetError ?? reset)()}>Try again</Button>
            {outageActive && (
              <Button
                theme="primary"
                onClick={() => {
                  setOutageSimulated(false);
                  (resetError ?? reset)();
                }}
              >
                Disable Simulated Outage & Retry
              </Button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-96 items-center justify-center p-8">
      <div className="border-ink-terracotta/20 bg-surface dark:border-ink-terracotta/40 w-full max-w-md rounded-2xl border p-8 shadow-lg">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="bg-ink-terracotta/10 mb-4 flex h-14 w-14 items-center justify-center rounded-full">
            <svg
              className="text-ink-terracotta h-7 w-7"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={1.5}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z"
              />
            </svg>
          </div>
          <h2 className="text-foreground mb-2 text-xl font-semibold">
            Something went wrong
          </h2>
          <p className="text-foreground-muted text-sm">{displayMessage}</p>
        </div>
        <div className="flex flex-col gap-2">
          <Button onClick={() => (resetError ?? reset)()}>Try again</Button>
          {outageActive && (
            <Button
              theme="primary"
              onClick={() => {
                setOutageSimulated(false);
                (resetError ?? reset)();
              }}
            >
              Disable Simulated Outage & Retry
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
