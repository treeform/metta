"use client";

import { EpisodeCard } from "../components/EpisodeCard";
import { useV2Explorer } from "../V2ExplorerContext";

export function EpisodeRequestsList() {
  const { data } = useV2Explorer();

  if (data.episodeRequests.length === 0) {
    return (
      <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        No XP requests yet.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {data.episodeRequests.map((ep) => (
        <EpisodeCard key={ep.id} ep={ep} showCreated />
      ))}
    </div>
  );
}
