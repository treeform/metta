"use client";

import { PropsWithChildren } from "react";

import { Button } from "@/components/Button";
import { captureAnalyticsEvent } from "@/lib/analytics/client";
import { AnalyticsEventName } from "@/lib/analytics/events";

type TrackedButtonProps = PropsWithChildren<{
  onClick?: () => void;
  theme?: "primary" | "outline";
  type?: "button" | "submit";
  disabled?: boolean;
  analyticsEvent?: AnalyticsEventName;
  analyticsProperties?: Record<
    string,
    string | number | boolean | null | undefined
  >;
}>;

export function TrackedButton({
  onClick,
  children,
  theme = "outline",
  type = "button",
  disabled = false,
  analyticsEvent,
  analyticsProperties,
}: TrackedButtonProps) {
  return (
    <Button
      type={type}
      theme={theme}
      disabled={disabled}
      onClick={() => {
        if (analyticsEvent) {
          captureAnalyticsEvent(analyticsEvent, analyticsProperties);
        }
        onClick?.();
      }}
    >
      {children}
    </Button>
  );
}
