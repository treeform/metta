import { redirect } from "next/navigation";

import { homeRoute } from "@observatory/lib/routes";

export default async function Home() {
  redirect(homeRoute());
}
