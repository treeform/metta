"use client";

import clsx from "clsx";
import Link from "next/link";
import { FC, MouseEventHandler, PropsWithChildren } from "react";

import { captureAnalyticsEvent } from "@/lib/analytics/client";
import { AnalyticsEventName } from "@/lib/analytics/events";

type Props = PropsWithChildren<{
  href: string;
  theme?: "primary" | "outline";
  onClick?: MouseEventHandler<HTMLAnchorElement>;
  analyticsEvent?: AnalyticsEventName;
  analyticsProperties?: Record<
    string,
    string | number | boolean | null | undefined
  >;
}>;

export const LinkButton: FC<Props> = ({
  href,
  children,
  theme = "outline",
  onClick,
  analyticsEvent,
  analyticsProperties,
}) => {
  return (
    <Link
      href={href}
      onClick={(event) => {
        if (analyticsEvent) {
          captureAnalyticsEvent(analyticsEvent, analyticsProperties);
        }
        onClick?.(event);
      }}
      className={clsx(
        "rounded-md px-[0.6em] py-[0.4em] xs:px-3 xs:py-2",
        "text-[0.9em] font-bold",
        "border border-[#859fbe]/30",
        "transition-all duration-300 ease-in-out",
        theme === "primary"
          ? "shadow-button shadow-[#0e2758]/30"
          : "hover:shadow-button hover:shadow-[#0e2758]/15",
        "hover:underline",
        theme === "primary" && "bg-[#0e2758] text-[#bacbf5]",
        theme === "outline" &&
          "bg-[#bacbf5]/20 text-[#0e2758] hover:bg-[#bacbf5]/30",
        "hover:translate-y-[-2px]",
      )}
    >
      {children}
    </Link>
  );
};
