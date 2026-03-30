"use client";

import { useEffect, useState } from "react";
import { TrackedLink } from "@/components/analytics/TrackedLink";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";

type AuthState = "unknown" | "authenticated" | "unauthenticated";
const UNAUTHENTICATED_LABEL = "sign in";
const AUTHENTICATED_LABEL = "my dashboard";
const UNAUTHENTICATED_WIDTH = "3.05em";
const AUTHENTICATED_WIDTH = "7.0em";

export function HomepageAuthLink() {
  const [authState, setAuthState] = useState<AuthState>("unknown");
  const label =
    authState === "authenticated" ? AUTHENTICATED_LABEL : UNAUTHENTICATED_LABEL;

  useEffect(() => {
    const controller = new AbortController();

    async function loadAuthState() {
      try {
        const response = await fetch("/api/user", {
          credentials: "same-origin",
          cache: "no-store",
          signal: controller.signal,
        });

        setAuthState(response.ok ? "authenticated" : "unauthenticated");
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        console.error("Failed to detect homepage auth state", error);
        setAuthState("unauthenticated");
      }
    }

    void loadAuthState();

    return () => controller.abort();
  }, []);

  return (
    <TrackedLink
      href="/observatory"
      analyticsEvent={ANALYTICS_EVENTS.homepageDashboardLinkClicked}
      analyticsProperties={{
        source: ANALYTICS_SOURCES.homepage,
        auth_state: authState,
      }}
      className="ias-link"
      style={{
        display: "inline-grid",
        width:
          authState === "authenticated"
            ? AUTHENTICATED_WIDTH
            : UNAUTHENTICATED_WIDTH,
        font: "500 14px/21px 'Merriweather Sans', sans-serif",
        whiteSpace: "nowrap",
        textAlign: "right",
        overflow: "hidden",
        transition: "width 220ms ease-out",
      }}
    >
      <span
        key={label}
        style={{
          gridArea: "1 / 1",
          animation: "homepage-auth-link-swap 180ms ease-out",
          justifySelf: "end",
        }}
      >
        {label}
      </span>
      <style>{`
        @keyframes homepage-auth-link-swap {
          from {
            opacity: 0;
            transform: translateY(0.18rem);
            filter: blur(2px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
            filter: blur(0);
          }
        }
      `}</style>
    </TrackedLink>
  );
}
