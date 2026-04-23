export default function Loading() {
  return (
    <div className="grid min-w-0 gap-5 p-[3px] xl:grid-cols-2 xl:items-stretch">
      {/* Left column */}
      <div className="min-w-0 space-y-3 xl:contents">
        {/* Hero card skeleton */}
        <div className="bg-surface animate-pulse rounded-[1.75rem] border border-white/10 p-6 shadow-sm xl:col-start-1 xl:row-start-1">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="bg-border-subtle h-6 w-48 rounded-full" />
              <div className="bg-border-subtle h-8 w-24 rounded-full" />
            </div>
            <div className="bg-border-subtle h-7 w-[60%] rounded" />
            <div className="bg-border-subtle h-4 w-full rounded" />
            <div className="bg-border-subtle h-4 w-3/4 rounded" />
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <div
                  key={i}
                  className="bg-border-subtle h-[3.7rem] rounded-[1.05rem]"
                />
              ))}
            </div>
            <div className="grid gap-2 sm:grid-cols-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div
                  key={i}
                  className="bg-border-subtle h-[4.5rem] rounded-[1.15rem]"
                />
              ))}
            </div>
          </div>
        </div>

        {/* Top Games skeleton */}
        <div className="bg-surface animate-pulse rounded-[1.5rem] border border-white/8 p-5 shadow-sm xl:col-start-1 xl:row-start-2">
          <div className="bg-border-subtle mb-4 h-5 w-28 rounded" />
          <div className="space-y-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="flex gap-4">
                <div className="bg-border-subtle h-4 w-8 rounded" />
                <div className="bg-border-subtle h-4 w-32 rounded" />
                <div className="bg-border-subtle h-4 w-16 rounded" />
                <div className="bg-border-subtle h-4 w-12 rounded" />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Right column */}
      <div className="min-w-0 space-y-3 xl:contents">
        {/* Bracket card skeleton */}
        <div className="bg-surface animate-pulse rounded-[1.75rem] border border-white/10 p-6 shadow-sm xl:col-start-2 xl:row-start-1">
          <div className="space-y-3">
            <div className="bg-border-subtle h-7 w-32 rounded" />
            <div className="bg-border-subtle h-4 w-64 rounded" />
            <div className="bg-border-subtle h-[210px] rounded-[1.3rem]" />
            <div className="flex gap-2 overflow-hidden">
              {Array.from({ length: 6 }).map((_, i) => (
                <div
                  key={i}
                  className="bg-border-subtle h-[7.5rem] w-[4.95rem] shrink-0 rounded-[1rem]"
                />
              ))}
            </div>
          </div>
        </div>

        {/* Top Players skeleton */}
        <div className="bg-surface animate-pulse rounded-[1.5rem] border border-white/8 p-5 shadow-sm xl:col-start-2 xl:row-start-2">
          <div className="bg-border-subtle mb-4 h-5 w-28 rounded" />
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex gap-4">
                <div className="bg-border-subtle h-4 w-8 rounded" />
                <div className="bg-border-subtle h-4 w-36 rounded" />
                <div className="bg-border-subtle h-4 w-20 rounded" />
                <div className="bg-border-subtle h-4 w-24 rounded" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
