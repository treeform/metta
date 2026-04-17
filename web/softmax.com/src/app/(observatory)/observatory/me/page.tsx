import { Metadata } from "next";
import { Suspense } from "react";

import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { MyDashboardContent } from "@observatory/components/MyDashboardContent";
import { Spinner } from "@observatory/components/Spinner";

export default function MyDashboardPage() {
  return (
    <StandardPageLayout>
      <div className="space-y-1">
        <h1 className="text-foreground font-serif text-2xl font-semibold">
          My Dashboard
        </h1>
        <p className="text-foreground-muted text-sm">
          Your policies, rankings, and recent match activity
        </p>
      </div>
      <Suspense
        fallback={
          <div className="grid min-h-80 place-items-center">
            <Spinner size="lg" />
          </div>
        }
      >
        <MyDashboardContent />
      </Suspense>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "My Dashboard | Observatory",
};
