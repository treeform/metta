"use client";

import { useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { usePathname, useSearchParams } from "next/navigation";

import {
  FEEDBACK_QUERY_PARAM,
  buildFeedbackHref,
  buildFeedbackPageRoute,
} from "./pageRoute";
import type { FeedbackViewerStatus } from "./types";

const FeedbackWidget = dynamic(
  () => import("./FeedbackWidget").then((module) => module.FeedbackWidget),
  { loading: () => null },
);

const FEEDBACK_SESSION_STORAGE_KEY = "softmax.feedback.active-session";

type FeedbackApiResult<T> =
  | { data: T; error: null }
  | { data: null; error: string };

async function readFeedbackJson<T>(
  response: Response,
): Promise<FeedbackApiResult<T>> {
  const payload = (await response.json()) as { error?: string } & T;
  if (!response.ok) {
    return {
      data: null,
      error: payload.error ?? `Feedback request failed (${response.status})`,
    };
  }

  return { data: payload, error: null };
}

async function fetchFeedbackViewer(): Promise<
  FeedbackApiResult<FeedbackViewerStatus>
> {
  const response = await fetch("/api/feedback/viewer", {
    cache: "no-store",
  });
  return readFeedbackJson<FeedbackViewerStatus>(response);
}

function shouldDisableFeedbackOnPath(pathname: string): boolean {
  return (
    pathname === "/feedback" ||
    pathname.startsWith("/feedback/") ||
    pathname === "/sign-in" ||
    pathname === "/complete-profile"
  );
}

function buildFeedbackSignInHref(relativeUrl: string): string {
  return `/sign-in?redirect_url=${encodeURIComponent(relativeUrl)}`;
}

export function FeedbackBootstrap() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const search = searchParams.toString();
  const sessionIdFromUrl = searchParams.get(FEEDBACK_QUERY_PARAM);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [viewer, setViewer] = useState<FeedbackViewerStatus | null>(null);
  const [viewerError, setViewerError] = useState<string | null>(null);
  const isDisabledPath = shouldDisableFeedbackOnPath(pathname);
  const pageRoute = useMemo(
    () => buildFeedbackPageRoute(`${pathname}${search ? `?${search}` : ""}`),
    [pathname, search],
  );

  useEffect(() => {
    if (isDisabledPath) {
      setActiveSessionId(null);
      setViewer(null);
      setViewerError(null);
      return;
    }

    if (typeof window === "undefined") {
      return;
    }

    if (sessionIdFromUrl) {
      window.sessionStorage.setItem(
        FEEDBACK_SESSION_STORAGE_KEY,
        sessionIdFromUrl,
      );
      setActiveSessionId(sessionIdFromUrl);
      return;
    }

    const storedSessionId = window.sessionStorage.getItem(
      FEEDBACK_SESSION_STORAGE_KEY,
    );
    if (!storedSessionId) {
      setActiveSessionId(null);
      setViewer(null);
      setViewerError(null);
      return;
    }

    setActiveSessionId(storedSessionId);
    const restoredHref = buildFeedbackHref(
      `${pathname}${search ? `?${search}` : ""}`,
      storedSessionId,
    );
    const currentHref = `${pathname}${search ? `?${search}` : ""}`;
    if (restoredHref !== currentHref) {
      window.history.replaceState(null, "", restoredHref);
    }
  }, [isDisabledPath, pathname, search, sessionIdFromUrl]);

  useEffect(() => {
    if (!activeSessionId) {
      return;
    }

    const sessionId = activeSessionId;
    let cancelled = false;

    async function loadViewer() {
      const nextViewer = await fetchFeedbackViewer();
      if (cancelled) {
        return;
      }

      if (nextViewer.error || !nextViewer.data) {
        setViewer(null);
        setViewerError(nextViewer.error ?? "Unable to load feedback viewer");
        return;
      }

      if (!nextViewer.data.isAuthenticated) {
        window.location.assign(
          buildFeedbackSignInHref(
            buildFeedbackHref(
              `${pathname}${search ? `?${search}` : ""}`,
              sessionId,
            ),
          ),
        );
        return;
      }

      setViewer(nextViewer.data);
      setViewerError(null);
    }

    void loadViewer();

    return () => {
      cancelled = true;
    };
  }, [activeSessionId, pathname, search]);

  function closeFeedback() {
    setActiveSessionId(null);
    setViewer(null);
    setViewerError(null);

    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem(FEEDBACK_SESSION_STORAGE_KEY);
      window.location.assign("/feedback");
    }
  }

  if (!activeSessionId || isDisabledPath) {
    return null;
  }

  if (viewerError) {
    return (
      <div className="fixed bottom-4 left-4 z-[85] w-[min(360px,calc(100vw-32px))] rounded-3xl border border-[#b25c3b]/20 bg-[rgba(255,243,236,0.98)] p-4 text-sm text-[#b25c3b] shadow-[0_22px_50px_rgba(14,39,88,0.16)]">
        <div className="flex items-start justify-between gap-3">
          <p>{viewerError}</p>
          <button
            type="button"
            onClick={closeFeedback}
            className="text-xs font-semibold uppercase"
          >
            Exit
          </button>
        </div>
      </div>
    );
  }

  if (!viewer) {
    return (
      <div className="fixed bottom-4 left-4 z-[85] w-[min(320px,calc(100vw-32px))] rounded-3xl border border-[#0e2758]/10 bg-[rgba(255,253,244,0.98)] p-4 text-sm text-[#4a5f8c] shadow-[0_22px_50px_rgba(14,39,88,0.16)]">
        Loading…
      </div>
    );
  }

  if (!viewer.isSoftmaxTeamMember) {
    return (
      <div className="fixed bottom-4 left-4 z-[85] w-[min(360px,calc(100vw-32px))] rounded-3xl border border-[#0e2758]/10 bg-[rgba(255,253,244,0.98)] p-4 shadow-[0_22px_50px_rgba(14,39,88,0.16)]">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="mt-2 text-sm font-semibold text-[#0e2758]">
              Softmax team access required
            </p>
            <p className="mt-2 text-sm text-[#6b7ea6]">
              This session is active, but feedback tools are unavailable for
              this account.
            </p>
          </div>
          <button
            type="button"
            onClick={closeFeedback}
            className="text-xs font-semibold tracking-[0.08em] text-[#4a5f8c] uppercase"
          >
            Exit
          </button>
        </div>
      </div>
    );
  }

  return (
    <FeedbackWidget
      onClose={closeFeedback}
      pageRoute={pageRoute}
      sessionId={activeSessionId}
      viewerId={viewer.user!.id}
    />
  );
}
