import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function PolicyOverviewLoading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        {/* Policy header */}
        <div className="space-y-2">
          <div className="bg-border-subtle h-4 w-24 rounded" />
          <div className="bg-border-subtle h-7 w-48 rounded" />
          <div className="flex gap-3">
            <div className="bg-border-subtle h-4 w-32 rounded" />
            <div className="bg-border-subtle h-4 w-24 rounded" />
          </div>
        </div>
        {/* Versions table */}
        <div className="space-y-2">
          <div className="bg-border-subtle h-5 w-20 rounded" />
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="flex gap-4">
              <div className="bg-border-subtle h-4 w-12 rounded" />
              <div className="bg-border-subtle h-4 w-40 rounded" />
              <div className="bg-border-subtle h-4 w-24 rounded" />
            </div>
          ))}
        </div>
      </div>
    </StandardPageLayout>
  );
}
