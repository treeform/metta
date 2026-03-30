"use client";

import Link from "next/link";
import { CSSProperties, MouseEventHandler, PropsWithChildren } from "react";

import { captureAnalyticsEvent } from "@/lib/analytics/client";
import { AnalyticsEventName } from "@/lib/analytics/events";

type TrackedLinkProps = PropsWithChildren<{
  href: string;
  className?: string;
  style?: CSSProperties;
  analyticsEvent: AnalyticsEventName;
  analyticsProperties?: Record<
    string,
    string | number | boolean | null | undefined
  >;
  onClick?: MouseEventHandler<HTMLAnchorElement>;
  target?: "_blank" | "_self";
  rel?: string;
  ariaLabel?: string;
}>;

export function TrackedLink({
  href,
  className,
  style,
  analyticsEvent,
  analyticsProperties,
  onClick,
  target,
  rel,
  ariaLabel,
  children,
}: TrackedLinkProps) {
  return (
    <Link
      href={href}
      className={className}
      style={style}
      target={target}
      rel={rel}
      aria-label={ariaLabel}
      onClick={(event) => {
        captureAnalyticsEvent(analyticsEvent, analyticsProperties);
        onClick?.(event);
      }}
    >
      {children}
    </Link>
  );
}
