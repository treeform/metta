import { redirect } from "next/navigation";

import { tournamentRoute } from "@observatory/lib/routes";

export default function Home() {
  redirect(tournamentRoute());
}
