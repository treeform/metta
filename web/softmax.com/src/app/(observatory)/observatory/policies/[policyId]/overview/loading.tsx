import { Spinner } from "@observatory/components/Spinner";

export default function PolicyOverviewLoading() {
  return (
    <div className="grid min-h-80 place-items-center">
      <Spinner size="lg" />
    </div>
  );
}
