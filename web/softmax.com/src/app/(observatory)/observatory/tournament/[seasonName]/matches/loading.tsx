export default function MatchesLoading() {
  return (
    <div className="animate-pulse space-y-3">
      <div className="flex items-center gap-3">
        <div className="bg-border-subtle h-9 w-48 rounded" />
        <div className="bg-border-subtle h-9 w-32 rounded" />
      </div>
      <div className="space-y-2">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="bg-border-subtle h-16 rounded-lg" />
        ))}
      </div>
    </div>
  );
}
