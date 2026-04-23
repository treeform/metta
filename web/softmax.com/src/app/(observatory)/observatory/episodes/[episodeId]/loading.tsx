import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        {/* Episode header */}
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <div className="bg-border-subtle h-6 w-24 rounded" />
          <div className="bg-border-subtle h-4 w-64 rounded" />
          <div className="bg-border-subtle h-4 w-24 rounded" />
        </div>
        {/* Replay viewer placeholder */}
        <div className="bg-border-subtle h-64 rounded" />
        {/* Game stats */}
        <div className="bg-border-subtle h-32 rounded" />
        {/* Tags / attributes */}
        <div className="bg-border-subtle h-48 rounded" />
      </div>
    </StandardPageLayout>
  );
}
