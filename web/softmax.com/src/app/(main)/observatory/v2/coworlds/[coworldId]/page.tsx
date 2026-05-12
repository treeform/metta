import "@/observatory/style.css";
import "@/app/(observatory)/observatory/v2/v2.css";

import type { Metadata } from "next";

import { PublicCoworldShell } from "./PublicCoworldShell";

type PublicCoworldPageProps = {
  params: Promise<{ coworldId: string }>;
};

export default async function PublicCoworldPage({
  params,
}: PublicCoworldPageProps) {
  const { coworldId } = await params;

  return <PublicCoworldShell coworldId={coworldId} />;
}

export const metadata: Metadata = {
  title: "Coworld | Observatory",
};
