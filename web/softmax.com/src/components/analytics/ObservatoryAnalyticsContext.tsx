"use client";

import { use, useEffect, useMemo } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { AnalyticsProperties } from "@/components/analytics/AnalyticsProperties";
import { identifyAnalyticsUser } from "@/lib/analytics/client";
import { ANALYTICS_SURFACES } from "@/lib/analytics/surfaces";

type ObservatoryRole = "external" | "team" | "admin";

type ObservatoryAnalyticsContextProps = {
  userId: string;
  email: string | null;
  isActuallySoftmaxTeamMember: boolean;
  isActuallySoftmaxAdmin: boolean;
};

function getActualRole({
  isActuallySoftmaxAdmin,
  isActuallySoftmaxTeamMember,
}: Pick<
  ObservatoryAnalyticsContextProps,
  "isActuallySoftmaxAdmin" | "isActuallySoftmaxTeamMember"
>): ObservatoryRole {
  if (isActuallySoftmaxAdmin) {
    return "admin";
  }
  if (isActuallySoftmaxTeamMember) {
    return "team";
  }
  return "external";
}

export function ObservatoryAnalyticsContext({
  userId,
  email,
  isActuallySoftmaxTeamMember,
  isActuallySoftmaxAdmin,
}: ObservatoryAnalyticsContextProps) {
  const { actAsExternal } = use(AppContext);

  useEffect(() => {
    identifyAnalyticsUser(userId, email);
  }, [email, userId]);

  const actualRole = getActualRole({
    isActuallySoftmaxAdmin,
    isActuallySoftmaxTeamMember,
  });
  const effectiveRole: ObservatoryRole = actAsExternal
    ? "external"
    : actualRole;

  const properties = useMemo(
    () => ({
      surface: ANALYTICS_SURFACES.observatory,
      observatory_actual_role: actualRole,
      observatory_effective_role: effectiveRole,
    }),
    [actualRole, effectiveRole],
  );

  return <AnalyticsProperties properties={properties} />;
}
