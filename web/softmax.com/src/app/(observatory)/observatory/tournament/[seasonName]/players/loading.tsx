export default function Loading() {
  return (
    <div className="space-y-4">
      {/* Submit prompt skeleton */}
      <div className="animate-pulse space-y-2">
        <div className="bg-border-subtle h-4 w-64 rounded" />
        <div className="bg-border-subtle h-9 w-full rounded" />
      </div>

      {/* Players table skeleton */}
      <div className="animate-pulse space-y-2">
        {/* Table header */}
        <div className="border-border-subtle flex gap-4 border-b pb-2">
          <div className="bg-border-subtle h-4 w-36 rounded" />
          <div className="bg-border-subtle h-4 w-20 rounded" />
          <div className="bg-border-subtle h-4 w-20 rounded" />
          <div className="bg-border-subtle h-4 w-20 rounded" />
          <div className="bg-border-subtle h-4 w-20 rounded" />
        </div>
        {/* Table rows */}
        {Array.from({ length: 12 }).map((_, i) => (
          <div key={i} className="flex gap-4 py-1">
            <div className="bg-border-subtle h-4 w-36 rounded" />
            <div className="bg-border-subtle h-4 w-20 rounded" />
            <div className="bg-border-subtle h-4 w-20 rounded" />
            <div className="bg-border-subtle h-4 w-20 rounded" />
            <div className="bg-border-subtle h-4 w-20 rounded" />
          </div>
        ))}
      </div>
    </div>
  );
}
