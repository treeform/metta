"use client";

import { useEffect, useRef } from "react";
import { useSession } from "next-auth/react";

import { AnalyticsProperties } from "@/components/analytics/AnalyticsProperties";
import {
  identifyAnalyticsUser,
  resetAnalyticsUser,
} from "@/lib/analytics/client";
import { ANALYTICS_SURFACES } from "@/lib/analytics/surfaces";

export function MainSiteAnalyticsContext() {
  const { data: session, status } = useSession();
  const lastIdentifiedUserIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (status === "loading") {
      return;
    }

    const userId = session?.user?.id ?? null;

    if (!userId) {
      if (lastIdentifiedUserIdRef.current) {
        resetAnalyticsUser();
        lastIdentifiedUserIdRef.current = null;
      }
      return;
    }

    const email = session?.user?.email ?? null;
    identifyAnalyticsUser(userId, email);
    lastIdentifiedUserIdRef.current = userId;
  }, [session?.user?.email, session?.user?.id, status]);

  return (
    <AnalyticsProperties
      properties={{ surface: ANALYTICS_SURFACES.mainSite }}
    />
  );
}
