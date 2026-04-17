import "server-only";

import { cookies } from "next/headers";

import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import type { CredentialCreateResponse } from "@/observatory/lib/api";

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

export async function mintObservatoryUserCredential({
  name,
  expiresAt,
  scopes = ["write"],
}: {
  name: string;
  expiresAt?: Date;
  scopes?: string[];
}): Promise<CredentialCreateResponse> {
  const headers = await getApiHeadersFromSession();
  if (!headers["X-User-Id"] || !headers["X-Auth-Secret"]) {
    throw new Error(
      "Cannot mint an Observatory credential without an authenticated session",
    );
  }

  const response = await fetch(`${getObservatoryApiBaseUrl()}/credentials`, {
    method: "POST",
    headers: {
      ...headers,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      name,
      scopes,
      expires_at: expiresAt?.toISOString(),
    }),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(
      `Failed to mint Observatory credential (${response.status}): ${await response.text()}`,
    );
  }

  return response.json();
}

export async function getAuthToken(): Promise<string | null> {
  return null; // TODO - observatory doesn't rely on tokens anymore, but this breaks tracing code
}
