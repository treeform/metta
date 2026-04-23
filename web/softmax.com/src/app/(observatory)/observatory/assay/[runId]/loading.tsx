export default function Loading() {
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="animate-pulse space-y-6">
        {/* Header with back button */}
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="bg-border-subtle h-3 w-20 rounded" />
            <div className="bg-border-subtle h-4 w-64 rounded" />
            <div className="bg-border-subtle h-7 w-48 rounded" />
            <div className="flex gap-3">
              <div className="bg-border-subtle h-4 w-24 rounded" />
              <div className="bg-border-subtle h-4 w-20 rounded" />
            </div>
          </div>
          <div className="bg-border-subtle h-9 w-40 rounded" />
        </div>
        {/* Axis scores card */}
        <div className="bg-border-subtle h-40 rounded" />
        {/* Per-mission metrics card */}
        <div className="bg-border-subtle h-64 rounded" />
      </div>
    </div>
  );
}
