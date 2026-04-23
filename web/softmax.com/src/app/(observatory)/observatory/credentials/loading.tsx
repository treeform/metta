import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="animate-pulse space-y-10">
        <div className="space-y-2">
          <div className="bg-border-subtle h-7 w-40 rounded" />
          <div className="bg-border-subtle h-4 w-96 rounded" />
        </div>
        {/* User Credentials section */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <div className="bg-border-subtle h-6 w-48 rounded" />
              <div className="bg-border-subtle h-4 w-80 rounded" />
            </div>
            <div className="bg-border-subtle h-9 w-28 rounded" />
          </div>
          <div className="bg-border-subtle h-32 rounded" />
        </div>
        {/* Players section */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <div className="bg-border-subtle h-6 w-32 rounded" />
              <div className="bg-border-subtle h-4 w-80 rounded" />
            </div>
            <div className="bg-border-subtle h-9 w-28 rounded" />
          </div>
          <div className="bg-border-subtle h-32 rounded" />
        </div>
      </div>
    </StandardPageLayout>
  );
}
