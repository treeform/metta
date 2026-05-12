import { NextResponse } from "next/server";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import { getApiHeadersFromSession } from "@/observatory/auth/server";

type ClaimRouteProps = {
  params: Promise<{ sessionId: string }>;
};

type JoinResponse = {
  player_url: string;
};

export async function GET(_request: Request, { params }: ClaimRouteProps) {
  const { sessionId } = await params;
  const base = getObservatoryApiBaseUrl().replace(/\/+$/, "");
  const headers = await getApiHeadersFromSession();
  const response = await fetch(
    `${base}/v2/coworlds/play/session/${sessionId}/join`,
    {
      method: "POST",
      headers,
      cache: "no-store",
    },
  );

  if (!response.ok) {
    return new Response(await response.text(), { status: response.status });
  }

  const join = (await response.json()) as JoinResponse;
  return NextResponse.redirect(join.player_url);
}
