import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { CURRENT_TOS_VERSION } from "@/lib/tos";

function buildRedirectUrl(request: NextRequest, pathname: string): URL {
  const url = new URL(pathname, request.url);
  url.searchParams.set(
    "redirect_url",
    `${request.nextUrl.pathname}${request.nextUrl.search}`,
  );
  return url;
}

function isPublicObservatoryPath(pathname: string): boolean {
  return (
    /^\/observatory\/v2\/coworlds\/[^/]+$/.test(pathname) ||
    /^\/observatory\/v2\/coworld-play\/[^/]+\/(?:join|claim)$/.test(pathname)
  );
}

export default auth(async function proxy(request) {
  if (isPublicObservatoryPath(request.nextUrl.pathname)) {
    return NextResponse.next();
  }

  const userId = request.auth?.user?.id;
  if (!userId) {
    return NextResponse.redirect(buildRedirectUrl(request, "/sign-in"));
  }

  const user = await prisma.user.findUnique({
    where: { id: userId },
    select: {
      profileCompleted: true,
      tosVersion: true,
    },
  });

  if (!user) {
    return NextResponse.redirect(buildRedirectUrl(request, "/sign-in"));
  }

  if (!user.profileCompleted || user.tosVersion !== CURRENT_TOS_VERSION) {
    return NextResponse.redirect(
      buildRedirectUrl(request, "/complete-profile"),
    );
  }

  return NextResponse.next();
});

export const config = {
  matcher: ["/observatory/:path*"],
};
