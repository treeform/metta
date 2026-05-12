import { NextResponse } from "next/server";

type JoinRouteProps = {
  params: Promise<{ sessionId: string }>;
};

export async function GET(_request: Request, { params }: JoinRouteProps) {
  const { sessionId } = await params;
  return NextResponse.redirect(
    new URL(`/observatory/v2/coworld-play/${sessionId}/claim`, _request.url),
  );
}
