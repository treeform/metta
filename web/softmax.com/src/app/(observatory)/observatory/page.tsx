import { redirect } from "next/navigation";

import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { getActAsExternal } from "@/observatory/auth/server";
import { policiesRoute, universeRoute } from "@observatory/lib/routes";

export default async function Home() {
  const session = await auth();
  const userId = session?.user?.id;
  const [user, actAsExternal] = await Promise.all([
    userId ? loadUserById(userId) : null,
    getActAsExternal(),
  ]);

  redirect(
    user?.isSoftmaxTeamMember && !actAsExternal
      ? universeRoute()
      : policiesRoute(),
  );
}
