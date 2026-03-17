import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  const requestUrl = new URL(request.url);
  const baseUrl = new URL(process.env.NEXTAUTH_URL || "https://localhost:3000");
  requestUrl.hostname = baseUrl.hostname;
  requestUrl.port = baseUrl.port;
  requestUrl.protocol = baseUrl.protocol;

  const loginUrl = new URL("/cli-login", requestUrl);
  const callback = requestUrl.searchParams.get("callback");
  if (callback) {
    loginUrl.searchParams.set("callback", callback);
  }

  // Backwards-compatibility shim for older CLI/browser links that still enter
  // through /api/tokens/cli. The real flow now lives under /cli-login, so this
  // can go away once legacy entrypoints stop linking here.
  return NextResponse.redirect(loginUrl);
}
