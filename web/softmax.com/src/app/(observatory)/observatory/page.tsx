import { redirect } from "next/navigation";

import { observatoryV2Route } from "@observatory/lib/routes";

export default async function Home() {
  redirect(observatoryV2Route());
}
