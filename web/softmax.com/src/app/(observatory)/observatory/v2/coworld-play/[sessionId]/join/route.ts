import { NextResponse } from "next/server";

type JoinRouteProps = {
  params: Promise<{ sessionId: string }>;
};

function claimUrl(request: Request, sessionId: string): URL {
  const requestUrl = new URL(request.url);
  const forwardedHost =
    request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  const host = forwardedHost?.split(",")[0].trim() || requestUrl.host;
  const forwardedProto = request.headers.get("x-forwarded-proto");
  const protocol =
    forwardedProto?.split(",")[0].trim() || requestUrl.protocol.slice(0, -1);
  return new URL(
    `/observatory/v2/coworld-play/${sessionId}/claim`,
    `${protocol}://${host}`,
  );
}

export async function GET(request: Request, { params }: JoinRouteProps) {
  const { sessionId } = await params;
  return NextResponse.redirect(claimUrl(request, sessionId));
}
