import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        {/* Header with back button */}
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="bg-border-subtle h-3 w-16 rounded" />
            <div className="bg-border-subtle h-7 w-48 rounded" />
            <div className="flex gap-3">
              <div className="bg-border-subtle h-4 w-40 rounded" />
              <div className="bg-border-subtle h-4 w-32 rounded" />
            </div>
          </div>
          <div className="bg-border-subtle h-9 w-32 rounded" />
        </div>
        {/* Summary grid card */}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 7 }).map((_, i) => (
            <div key={i} className="space-y-1">
              <div className="bg-border-subtle h-3 w-24 rounded" />
              <div className="bg-border-subtle h-5 w-36 rounded" />
            </div>
          ))}
        </div>
        {/* Submitted policies table */}
        <div className="space-y-3">
          <div className="bg-border-subtle h-6 w-40 rounded" />
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="flex gap-4">
              <div className="bg-border-subtle h-5 w-40 rounded" />
              <div className="bg-border-subtle h-5 w-24 rounded" />
              <div className="bg-border-subtle h-5 w-28 rounded" />
              <div className="bg-border-subtle h-5 w-32 rounded" />
            </div>
          ))}
        </div>
      </div>
    </StandardPageLayout>
  );
}
