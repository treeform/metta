"use client";

import { useState } from "react";

import type { V2EnvConfigDetail } from "@observatory/lib/api";

import { apiGet } from "../shared";

export function EnvConfigLink({
  envConfigId,
  label,
}: {
  envConfigId: string;
  label: string;
}) {
  const [downloading, setDownloading] = useState(false);

  async function handleClick() {
    setDownloading(true);
    try {
      const detail = await apiGet<V2EnvConfigDetail>(
        `/v2/env-configs/${envConfigId}`,
      );
      const blob = new Blob([JSON.stringify(detail.config, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${detail.name ?? detail.id}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <button
      type="button"
      onClick={(event) => {
        event.stopPropagation();
        void handleClick();
      }}
      disabled={downloading}
      className="cursor-pointer text-left text-[var(--accent-strong)] underline decoration-dotted underline-offset-2 hover:text-[var(--accent)] disabled:opacity-60"
    >
      {downloading ? "Downloading..." : label}
    </button>
  );
}
