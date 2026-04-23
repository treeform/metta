export default function EpisodeJobsLoading() {
  return (
    <div className="mx-auto max-w-[1600px] p-5">
      <div className="animate-pulse space-y-4">
        <div className="flex items-center justify-between">
          <div className="bg-border-subtle h-6 w-32 rounded" />
          <div className="bg-border-subtle h-8 w-24 rounded" />
        </div>
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex gap-4">
              <div className="bg-border-subtle h-4 w-20 rounded" />
              <div className="bg-border-subtle h-4 w-48 rounded" />
              <div className="bg-border-subtle h-4 w-16 rounded" />
              <div className="bg-border-subtle h-4 flex-1 rounded" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
