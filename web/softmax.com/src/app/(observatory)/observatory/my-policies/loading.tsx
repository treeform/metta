import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

export default function Loading() {
  return (
    <StandardPageLayout>
      {/* Hero section with border-b, mirrors page.tsx wrapper */}
      <div className="border-border mb-6 space-y-4 border-b pb-6">
        {/* Headline skeleton — two lines like the editorial h1 */}
        <div className="animate-pulse space-y-2">
          <div className="bg-border-subtle h-8 w-[85%] rounded" />
          <div className="bg-border-subtle h-8 w-[55%] rounded" />
        </div>

        {/* Recent uploads skeleton — flat scrollable list */}
        <div className="animate-pulse">
          <div className="bg-border-subtle mb-1.5 h-3 w-24 rounded" />
          <div className="max-h-44 space-y-0">
            {Array.from({ length: 5 }).map((_, i) => (
              <div
                key={i}
                className="border-border-subtle flex items-baseline gap-x-2 border-b py-1 last:border-b-0"
              >
                {/* Active dot */}
                <div className="bg-border-subtle relative top-[-1px] h-1.5 w-1.5 shrink-0 rounded-full" />
                {/* Policy name */}
                <div className="bg-border-subtle h-3 w-28 shrink-0 rounded" />
                {/* Rank / season info */}
                <div className="bg-border-subtle h-3 w-16 shrink-0 rounded" />
                {/* Timestamp — right-aligned */}
                <div className="bg-border-subtle ml-auto h-3 w-12 shrink-0 rounded" />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* "Your policies" card skeleton — mirrors Card with title */}
      <div>
        <div className="border-border mb-3 border-b pb-2">
          <div className="bg-border-subtle h-5 w-32 animate-pulse rounded" />
        </div>
        <div className="animate-pulse p-4">
          {/* Table header row */}
          <div className="mb-3 flex gap-4">
            <div className="bg-border-subtle h-3 w-20 rounded" />
            <div className="bg-border-subtle h-3 w-16 rounded" />
            <div className="bg-border-subtle h-3 w-12 rounded" />
            <div className="bg-border-subtle h-3 w-12 rounded" />
            <div className="bg-border-subtle h-3 w-20 rounded" />
          </div>
          {/* Table data rows */}
          <div className="space-y-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex gap-4">
                <div className="bg-border-subtle h-4 w-36 rounded" />
                <div className="bg-border-subtle h-4 w-24 rounded" />
                <div className="bg-border-subtle h-4 w-16 rounded" />
                <div className="bg-border-subtle h-4 w-16 rounded" />
                <div className="bg-border-subtle h-4 w-20 rounded" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}
