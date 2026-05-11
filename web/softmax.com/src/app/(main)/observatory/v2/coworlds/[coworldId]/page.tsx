import "@/observatory/style.css";
import "@/app/(observatory)/observatory/v2/v2.css";

import type { Metadata } from "next";

import { CoworldDetail } from "@/app/(observatory)/observatory/v2/details/CoworldDetail";

type PublicCoworldPageProps = {
  params: Promise<{ coworldId: string }>;
};

export default async function PublicCoworldPage({
  params,
}: PublicCoworldPageProps) {
  const { coworldId } = await params;

  return (
    <main className="observatory-v2 min-h-screen w-full bg-[var(--bg)] text-[var(--fg)]">
      <div className="mx-auto max-w-[1280px] px-8 py-8">
        <CoworldDetail coworldId={coworldId} />
      </div>
    </main>
  );
}

export const metadata: Metadata = {
  title: "Coworld | Observatory",
};
