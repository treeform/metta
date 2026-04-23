import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="space-y-4">
        <div className="animate-pulse space-y-1">
          <div className="bg-border-subtle h-7 w-32 rounded" />
          <div className="bg-border-subtle h-4 w-56 rounded" />
        </div>
        <div className="bg-surface border-border rounded-lg border p-5 shadow-sm">
          <div className="animate-pulse space-y-4">
            <div className="bg-border-subtle h-9 w-64 rounded" />
            <div className="space-y-2">
              {Array.from({ length: 10 }).map((_, i) => (
                <div key={i} className="flex gap-4">
                  <div className="bg-border-subtle h-4 w-40 rounded" />
                  <div className="bg-border-subtle h-4 w-24 rounded" />
                  <div className="bg-border-subtle h-4 w-20 rounded" />
                  <div className="bg-border-subtle h-4 flex-1 rounded" />
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}
