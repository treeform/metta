import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-6">
        <div className="bg-border-subtle h-7 w-32 rounded" />
        <div className="max-w-lg space-y-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="space-y-1.5">
              <div className="bg-border-subtle h-4 w-20 rounded" />
              <div className="bg-border-subtle h-9 w-full rounded" />
            </div>
          ))}
          <div className="bg-border-subtle h-9 w-24 rounded" />
        </div>
      </div>
    </StandardPageLayout>
  );
}
