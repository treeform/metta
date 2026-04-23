import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        <div className="space-y-2">
          <div className="bg-border-subtle h-7 w-24 rounded" />
          <div className="bg-border-subtle h-4 w-96 rounded" />
        </div>
        {/* Table card */}
        <div className="space-y-3">
          <div className="bg-border-subtle h-8 rounded" />
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="flex gap-4">
              <div className="bg-border-subtle h-5 w-48 rounded" />
              <div className="bg-border-subtle h-5 w-40 rounded" />
              <div className="bg-border-subtle h-5 w-32 rounded" />
              <div className="bg-border-subtle h-5 flex-1 rounded" />
            </div>
          ))}
        </div>
      </div>
    </StandardPageLayout>
  );
}
