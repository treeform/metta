import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="space-y-6 py-4">
        <div className="animate-pulse space-y-3">
          <div className="bg-border-subtle h-4 w-48 rounded" />
          <div className="bg-border-subtle h-3 w-72 rounded" />
        </div>
        <div className="animate-pulse space-y-2">
          <div className="bg-border-subtle h-[160px] w-full rounded" />
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="animate-pulse space-y-2">
            <div className="bg-border-subtle h-4 w-32 rounded" />
            <div className="bg-border-subtle h-3 w-full rounded" />
            <div className="bg-border-subtle h-3 w-5/6 rounded" />
            <div className="bg-border-subtle h-3 w-4/6 rounded" />
          </div>
          <div className="animate-pulse space-y-2">
            <div className="bg-border-subtle h-4 w-32 rounded" />
            <div className="bg-border-subtle h-3 w-full rounded" />
            <div className="bg-border-subtle h-3 w-5/6 rounded" />
            <div className="bg-border-subtle h-3 w-4/6 rounded" />
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}
