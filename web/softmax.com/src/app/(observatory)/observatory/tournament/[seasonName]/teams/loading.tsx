import { Card } from "@observatory/components/Card";

export default function Loading() {
  return (
    <Card title="Teams">
      <div className="animate-pulse space-y-2">
        {/* Table header */}
        <div className="border-border-subtle flex gap-4 border-b pb-2">
          <div className="bg-border-subtle h-4 w-40 rounded" />
          <div className="bg-border-subtle h-4 w-28 rounded" />
          <div className="bg-border-subtle h-4 w-28 rounded" />
        </div>
        {/* Table rows */}
        {Array.from({ length: 10 }).map((_, i) => (
          <div key={i} className="flex gap-4 py-2">
            <div className="flex w-40 gap-1">
              <div className="bg-border-subtle h-5 w-16 rounded" />
              <div className="bg-border-subtle h-5 w-16 rounded" />
            </div>
            <div className="bg-border-subtle h-4 w-28 rounded" />
            <div className="bg-border-subtle h-4 w-28 rounded" />
          </div>
        ))}
      </div>
    </Card>
  );
}
