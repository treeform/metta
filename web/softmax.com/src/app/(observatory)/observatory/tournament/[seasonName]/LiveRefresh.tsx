"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

export function LiveRefresh({
  active,
  interval = 30000,
}: {
  active: boolean;
  interval?: number;
}) {
  const router = useRouter();
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => router.refresh(), interval);
    return () => clearInterval(id);
  }, [active, interval, router]);
  return null;
}
