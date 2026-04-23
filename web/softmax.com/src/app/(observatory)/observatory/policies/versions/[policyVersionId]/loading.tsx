export default function Loading() {
  return (
    <div className="mx-auto max-w-[1600px] space-y-6 p-6">
      {/* Header */}
      <div className="animate-pulse space-y-1">
        <div className="bg-border-subtle h-3 w-24 rounded" />
        <div className="bg-border-subtle h-7 w-56 rounded" />
        <div className="flex gap-3">
          <div className="bg-border-subtle h-4 w-32 rounded" />
          <div className="bg-border-subtle h-4 w-40 rounded" />
          <div className="bg-border-subtle h-4 w-48 rounded" />
        </div>
      </div>

      {/* Stage chart card */}
      <div className="animate-pulse">
        <div className="bg-border-subtle h-[200px] rounded-lg" />
      </div>

      {/* Memberships + Jobs cards */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="animate-pulse space-y-2">
          <div className="bg-border-subtle h-5 w-40 rounded" />
          <div className="bg-border-subtle h-24 rounded-lg" />
        </div>
        <div className="animate-pulse space-y-2">
          <div className="bg-border-subtle h-5 w-28 rounded" />
          <div className="bg-border-subtle h-24 rounded-lg" />
        </div>
      </div>
    </div>
  );
}
