import { NextResponse } from "next/server";

import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { mintObservatoryUserCredential } from "@/observatory/auth/server";

const OBSERVATORY_SESSION_TOKEN_TTL_MS = 15 * 60 * 1000;
const NO_STORE_HEADERS = {
  "Cache-Control": "no-store, max-age=0",
};

export async function POST() {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) {
    return NextResponse.json(
      { error: "Unauthorized" },
      { status: 401, headers: NO_STORE_HEADERS },
    );
  }

  const user = await loadUserById(userId);
  if (!user?.isSoftmaxTeamMember) {
    return NextResponse.json(
      { error: "Observatory services are restricted to Softmax team members." },
      { status: 403, headers: NO_STORE_HEADERS },
    );
  }

  const expirationTime = new Date(
    Date.now() + OBSERVATORY_SESSION_TOKEN_TTL_MS,
  );
  const credential = await mintObservatoryUserCredential({
    name: `observatory-session-${crypto.randomUUID()}`,
    expiresAt: expirationTime,
  });

  return NextResponse.json(
    {
      token: credential.token,
      expiresAt: credential.expires_at ?? expirationTime.toISOString(),
    },
    { headers: NO_STORE_HEADERS },
  );
}
