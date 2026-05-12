"use client";

import { useEffect } from "react";

export function CoworldRedirect({ coworldId }: { coworldId: string }) {
  useEffect(() => {
    window.location.replace(
      `/observatory/v2#detail=coworld:${encodeURIComponent(coworldId)}`,
    );
  }, [coworldId]);
  return null;
}
