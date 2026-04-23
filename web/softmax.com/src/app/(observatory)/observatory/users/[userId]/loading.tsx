import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        {/* User header */}
        <div className="space-y-1">
          <div className="bg-border-subtle h-3 w-16 rounded" />
          <div className="bg-border-subtle h-7 w-48 rounded" />
        </div>
        {/* Stats bar */}
        <div className="flex gap-6">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="bg-border-subtle h-16 flex-1 rounded" />
          ))}
        </div>
        {/* Tournaments card */}
        <div className="bg-border-subtle h-48 rounded" />
        {/* Recent matches card */}
        <div className="bg-border-subtle h-64 rounded" />
      </div>
    </StandardPageLayout>
  );
}
