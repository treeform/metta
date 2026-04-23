import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      <div className="space-y-10">
        {/* I. Choose Season */}
        <div className="animate-pulse space-y-3">
          <div className="flex items-baseline gap-2">
            <div className="bg-border-subtle h-4 w-6 rounded" />
            <div className="bg-border-subtle h-5 w-36 rounded" />
          </div>
          <div className="flex gap-2.5">
            <div className="bg-border-subtle h-9 w-56 rounded" />
            <div className="bg-border-subtle h-9 w-32 rounded" />
          </div>
        </div>

        {/* II. Overall Rankings */}
        <div className="animate-pulse space-y-3">
          <div className="flex items-baseline gap-2">
            <div className="bg-border-subtle h-4 w-6 rounded" />
            <div className="bg-border-subtle h-5 w-40 rounded" />
          </div>
          <div className="space-y-2">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="flex gap-4">
                <div className="bg-border-subtle h-4 w-8 rounded" />
                <div className="bg-border-subtle h-4 w-36 rounded" />
                <div className="bg-border-subtle h-4 w-16 rounded" />
                <div className="bg-border-subtle h-4 w-12 rounded" />
              </div>
            ))}
          </div>
        </div>

        {/* III. How This Season Works */}
        <div className="animate-pulse space-y-3">
          <div className="flex items-baseline gap-2">
            <div className="bg-border-subtle h-4 w-8 rounded" />
            <div className="bg-border-subtle h-5 w-52 rounded" />
          </div>
          <div className="grid gap-3 lg:grid-cols-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="bg-border-subtle h-[140px] rounded-xl" />
            ))}
          </div>
        </div>

        {/* IV. Rankings by Stage */}
        <div className="animate-pulse space-y-3">
          <div className="flex items-baseline gap-2">
            <div className="bg-border-subtle h-4 w-8 rounded" />
            <div className="bg-border-subtle h-5 w-40 rounded" />
          </div>
          <div className="bg-border-subtle h-[200px] rounded-lg" />
        </div>

        {/* V. Policies and Stage Scores */}
        <div className="animate-pulse space-y-3">
          <div className="flex items-baseline gap-2">
            <div className="bg-border-subtle h-4 w-6 rounded" />
            <div className="bg-border-subtle h-5 w-56 rounded" />
          </div>
          <div className="space-y-2">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="flex gap-4">
                <div className="bg-border-subtle h-4 w-36 rounded" />
                <div className="bg-border-subtle h-4 w-20 rounded" />
                <div className="bg-border-subtle h-4 w-20 rounded" />
                <div className="bg-border-subtle h-4 w-20 rounded" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}
