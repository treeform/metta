import "server-only";

import { cookies } from "next/headers";

import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";

const ACT_AS_EXTERNAL_COOKIE = "act-as-external";

export async function getActAsExternal(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get(ACT_AS_EXTERNAL_COOKIE)?.value === "true";
}

export async function getApiHeadersFromSession(opts?: {
  actAsExternal?: boolean;
}): Promise<Record<string, string>> {
  try {
    const session = await auth();
    let headers: Record<string, string> = {};
    const userId = session?.user?.id;
    if (userId) {
      const user = await loadUserById(userId);
      if (!user) {
        throw new Error(`User not found: ${userId}`);
      }
      headers = {
        "X-User-Id": userId,
        "X-User-Email": user.email ?? "",
        "X-User-Is-Softmax-Team-Member": user.isSoftmaxTeamMember
          ? "true"
          : "false",
        "X-Auth-Secret": process.env.OBSERVATORY_AUTH_SECRET ?? "",
      };
      if (opts?.actAsExternal && user.isSoftmaxTeamMember) {
        headers["X-Act-As-External"] = "true";
      }
    }
    return headers;
  } catch (error) {
    console.error("Failed to load auth headers for Observatory API", error);
    return {};
  }
}

export async function getAuthToken(): Promise<string | null> {
  return null; // TODO - observatory doesn't rely on tokens anymore, but this breaks tracing code
}
