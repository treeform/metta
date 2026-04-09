import { redirect } from "next/navigation";

import { credentialsRoute } from "@observatory/lib/routes";

export default function PlayersPage() {
  redirect(credentialsRoute());
}
