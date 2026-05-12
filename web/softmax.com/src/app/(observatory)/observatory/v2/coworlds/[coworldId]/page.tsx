import type { Metadata } from "next";

import { CoworldRedirect } from "./CoworldRedirect";

type PublicCoworldPageProps = {
  params: Promise<{ coworldId: string }>;
};

export default async function PublicCoworldPage({
  params,
}: PublicCoworldPageProps) {
  const { coworldId } = await params;
  return <CoworldRedirect coworldId={coworldId} />;
}

export const metadata: Metadata = {
  title: "Coworld | Observatory",
};
