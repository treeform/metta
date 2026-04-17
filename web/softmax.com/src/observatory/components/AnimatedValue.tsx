"use client";

import { useEffect, useRef, useState } from "react";

type AnimatedValueProps = {
  value: string | number;
  className?: string;
  /** "improve" flashes sage, "decline" flashes terracotta, "neutral" flashes subtle gray */
  direction?: "improve" | "decline" | "neutral";
};

export function AnimatedValue({
  value,
  className = "",
  direction,
}: AnimatedValueProps) {
  const prevRef = useRef(value);
  const [animating, setAnimating] = useState(false);

  useEffect(() => {
    if (prevRef.current !== value) {
      prevRef.current = value;
      setAnimating(true);
      const timer = setTimeout(() => setAnimating(false), 600);
      return () => clearTimeout(timer);
    }
  }, [value]);

  const flashColor =
    direction === "improve"
      ? "bg-ink-sage/15"
      : direction === "decline"
        ? "bg-ink-terracotta/15"
        : "bg-foreground/5";

  return (
    <span
      className={`inline-block rounded-sm px-0.5 transition-colors duration-[600ms] ${animating ? flashColor : ""} ${className}`}
    >
      {value}
    </span>
  );
}
